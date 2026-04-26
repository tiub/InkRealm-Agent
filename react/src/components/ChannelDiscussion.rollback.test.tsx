// @vitest-environment jsdom

import "@/test/setup";

import {
  fetchProjectSnapshot,
  listExperiencePacks,
  requestAcceptanceReview,
  requestRoomStageReview,
  reviewAgentBasePromptProposal,
  reviewAgentExperiencePackProposal,
  streamRegenerateChatReply,
  streamChat,
  truncateChatHistory,
  updateAgentExperiencePacks,
  updateReviewPolicy,
} from "@/lib/api";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type {
  AcceptanceItem,
  ProjectSnapshot,
  RollbackRequest,
  RollbackSummary,
  Room,
  WorkflowState,
} from "@/lib/types";

import ChannelDiscussion from "./ChannelDiscussion";

vi.mock("@/lib/api", () => ({
  archiveAcceptanceItem: vi.fn(),
  cancelCanonEntry: vi.fn(),
  createAcceptanceItem: vi.fn(),
  createAgent: vi.fn(),
  createRoom: vi.fn(),
  deleteAcceptanceItem: vi.fn(),
  fetchProjectSnapshot: vi.fn(),
  generateNextChapter: vi.fn(),
  inviteAgentToRoom: vi.fn(),
  listExperiencePacks: vi.fn(async () => []),
  requestAcceptanceReview: vi.fn(),
  requestRoomStageReview: vi.fn(),
  reorderAcceptanceItems: vi.fn(),
  reorderRooms: vi.fn(),
  reviewAgentBasePromptProposal: vi.fn(),
  reviewAgentExperiencePackProposal: vi.fn(),
  reopenAcceptanceItem: vi.fn(),
  restoreAcceptanceItem: vi.fn(),
  streamRegenerateChatReply: vi.fn(),
  streamChat: vi.fn(),
  truncateChatHistory: vi.fn(),
  updateAgentExperiencePacks: vi.fn(),
  updateAcceptanceItem: vi.fn(),
  updateReviewPolicy: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

const UI = {
  viewRollbackDetail: "查看回退详情",
  rollbackDetail: "回退详情",
  jumpToRepairRoom: "跳到修补频道",
  noOpenRollbackHistory: "当前没有打开的回退请求，最近有已解决记录。",
  resolutionNote: "处理结果说明",
  resolved: "已解决",
  agentDetail: "Agent 详情",
  projectPatch: "项目优化补丁",
  experienceLayer: "经验包 / 方法论",
  optimizerReport: "独立优化层报告",
  optimizerLayerProposal: "建议改动层级",
  projectPatchLayer: "项目 Patch",
  appliedStatus: "已执行",
  codeLayer: "代码改造",
  codeRoute: "建议推代码优化",
  governanceSignals: "协作治理信号",
  readableResources: "可访问资料",
  resourceDetail: "资料详情",
  saveToAgent: "保存到 Agent",
  pendingReview: "待审核提案",
  reviewAndApply: "审核并应用",
};

const OWNER_LABEL = "Chief Director";
const DEFAULT_ROLLBACK_REASON = "Repair the upstream outline before continuing chapter execution.";
const DEFAULT_ROLLBACK_FIX = "Backfill the missing setup and then resume downstream execution.";

const baseWorkflow: WorkflowState = {
  stage: "stage3_director",
  approved_canon: 0,
  proposed_canon: 0,
  artifacts: [],
  recommended_action: "Continue the current room discussion.",
  next_chapter_number: 1,
  stage_gate: {
    allowed: false,
    rules_passed: false,
    quality_passed: false,
    threshold: 0,
    checks: [],
    missing_items: [],
  },
  chapter_gate: {
    allowed: false,
    required: [],
    missing: [],
    target_chapter_number: 1,
    fallback_used: false,
  },
  room_gate_summary: {
    total: 2,
    completed: 0,
    all_passed: false,
    passed_stages: [],
    pending_stages: ["stage2_outline", "stage3_director"],
  },
  blocking_room_stages: [],
  rollback_summary: {
    total: 0,
    open_total: 0,
    open_hard: 0,
    open_soft: 0,
    blocking_room_stages: [],
    blocking_target_room_stage: null,
  },
  rollback_blocking_room_stages: [],
  acceptance_summary: {
    total_rooms: 2,
    completed_rooms: 0,
    all_rooms_completed: false,
    pending_room_stages: ["stage2_outline", "stage3_director"],
    current_room_stage: "stage3_director",
    current_item_id: "acc-source",
    room_order: ["stage2_outline", "stage3_director"],
  },
  can_confirm: false,
  can_generate_outline: false,
  can_generate_chapter: false,
};

function createRoom(stage: string, title: string, chainId: string, ownerLabel = OWNER_LABEL): Room {
  return {
    room_id: `room-${stage}`,
    project_id: "project-1",
    stage,
    title,
    description: `${title} description`,
    owner_agent_id: "agent-owner",
    owner_agent_name: "director_agent",
    owner_agent_label: ownerLabel,
    chain_id: chainId,
    chain_aliases: [],
    latest_activity_at: "2026-04-02T10:00:00Z",
    latest_activity_preview: `${title} latest activity`,
    status: "active",
    sort_order: 0,
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
  };
}

function createAcceptanceItem(
  itemId: string,
  roomStage: string,
  title: string,
  sourceType: AcceptanceItem["source_type"] = "custom"
): AcceptanceItem {
  return {
    item_id: itemId,
    project_id: "project-1",
    room_stage: roomStage,
    source_type: sourceType,
    source_key: `${sourceType}:${itemId}`,
    title,
    supplemental_content: "",
    expected_result: "",
    discussion_direction: "",
    acceptance_criteria: [],
    status: "pending",
    sort_order: 0,
    has_history: false,
    latest_result_id: null,
    latest_result: null,
    results: [],
    system_check: null,
    can_edit: true,
    can_archive: true,
    can_delete: true,
    is_current: false,
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T09:00:00Z",
  };
}

function createRollbackRequest(overrides: Partial<RollbackRequest> = {}): RollbackRequest {
  return {
    rollback_id: overrides.rollback_id ?? "rollback-1",
    project_id: "project-1",
    source_room_stage: overrides.source_room_stage ?? "stage3_director",
    target_room_stage: overrides.target_room_stage ?? "stage2_outline",
    severity: overrides.severity ?? "hard",
    reason: overrides.reason ?? DEFAULT_ROLLBACK_REASON,
    expected_fix: overrides.expected_fix ?? DEFAULT_ROLLBACK_FIX,
    status: overrides.status ?? "open",
    source_acceptance_item_id: overrides.source_acceptance_item_id ?? "acc-source",
    target_acceptance_item_id: overrides.target_acceptance_item_id ?? "acc-target",
    source_chain_id: overrides.source_chain_id ?? "chain-stage3",
    source_packet_id: overrides.source_packet_id ?? "packet-1",
    resolution_note: overrides.resolution_note ?? null,
    created_at: overrides.created_at ?? "2026-04-02T10:00:00Z",
    updated_at: overrides.updated_at ?? "2026-04-02T10:30:00Z",
    resolved_at: overrides.resolved_at ?? null,
  };
}

type RoomMember = ProjectSnapshot["room_members"][number];

function createAgentMember(overrides: Partial<RoomMember> = {}): RoomMember {
  return {
    agent_id: overrides.agent_id ?? "agent-owner",
    project_id: "project-1",
    name: overrides.name ?? "director_agent",
    label: overrides.label ?? OWNER_LABEL,
    description: overrides.description ?? "Leads the current room and coordinates collaborators.",
    kind: overrides.kind ?? "owner",
    source: overrides.source ?? "system",
    status: overrides.status ?? "active",
    system_prompt: overrides.system_prompt ?? null,
    effective_system_prompt: overrides.effective_system_prompt ?? null,
    base_prompt_supplement: overrides.base_prompt_supplement ?? null,
    base_prompt_supplement_source: overrides.base_prompt_supplement_source ?? null,
    base_prompt_supplement_updated_at: overrides.base_prompt_supplement_updated_at ?? null,
    base_prompt_reviews: overrides.base_prompt_reviews ?? null,
    prompt_patch: overrides.prompt_patch ?? null,
    prompt_patch_source: overrides.prompt_patch_source ?? null,
    prompt_patch_updated_at: overrides.prompt_patch_updated_at ?? null,
    experience_packs: overrides.experience_packs ?? null,
    experience_pack_reviews: overrides.experience_pack_reviews ?? null,
    experience_pack_source: overrides.experience_pack_source ?? null,
    experience_pack_updated_at: overrides.experience_pack_updated_at ?? null,
    optimizer_report: overrides.optimizer_report ?? null,
    optimizer_report_source: overrides.optimizer_report_source ?? null,
    optimizer_report_updated_at: overrides.optimizer_report_updated_at ?? null,
    governance_signals: overrides.governance_signals ?? null,
    governance_signals_updated_at: overrides.governance_signals_updated_at ?? null,
    permissions: overrides.permissions ?? null,
    metadata: overrides.metadata ?? {},
    created_at: overrides.created_at ?? "2026-04-02T08:00:00Z",
    updated_at: overrides.updated_at ?? "2026-04-02T08:00:00Z",
  };
}

function createSnapshot(options?: {
  currentRoomStage?: string;
  rollbackRequests?: RollbackRequest[];
  rollbackSummary?: RollbackSummary;
  roomMembers?: RoomMember[];
  canonEntries?: ProjectSnapshot["canon_entries"];
  artifacts?: ProjectSnapshot["artifacts"];
  activity?: ProjectSnapshot["activity"];
  ownerLabel?: string;
}): ProjectSnapshot {
  const ownerLabel = options?.ownerLabel ?? OWNER_LABEL;
  const rooms = [
    createRoom("stage2_outline", "Outline Room", "chain-stage2", ownerLabel),
    createRoom("stage3_director", "Director Room", "chain-stage3", ownerLabel),
  ];
  const currentRoomStage = options?.currentRoomStage ?? "stage3_director";
  const rollbackRequests = options?.rollbackRequests ?? [createRollbackRequest()];
  const roomMembers = options?.roomMembers ?? [createAgentMember({ label: ownerLabel })];
  const canonEntries = options?.canonEntries ?? [];
  const artifacts = options?.artifacts ?? [];
  const activity = options?.activity ?? [];
  const rollbackSummary =
    options?.rollbackSummary ??
    ({
      total: rollbackRequests.length,
      open_total: rollbackRequests.filter((item) => item.status === "open").length,
      open_hard: rollbackRequests.filter((item) => item.status === "open" && item.severity === "hard").length,
      open_soft: rollbackRequests.filter((item) => item.status === "open" && item.severity === "soft").length,
      blocking_room_stages: rollbackRequests
        .filter((item) => item.status === "open" && item.severity === "hard")
        .map((item) => item.target_room_stage),
      blocking_target_room_stage:
        rollbackRequests.find((item) => item.status === "open" && item.severity === "hard")?.target_room_stage ?? null,
    } satisfies RollbackSummary);
  const sourceItem = createAcceptanceItem("acc-source", "stage3_director", "Source issue");
  const targetItem = createAcceptanceItem("acc-target", "stage2_outline", "Repair task", "rollback");

  return {
    project: {
      project_id: "project-1",
      title: "Test Project",
      genre: "Sci-Fi",
      premise: "Used for ChannelDiscussion regression tests.",
      status: "active",
      created_at: "2026-04-02T08:00:00Z",
      updated_at: "2026-04-02T10:30:00Z",
    },
    chain_id: "chain-stage3",
    provider: "test",
    model: "test-model",
    provider_source: "test",
    conversation: [],
    summary: {
      project: null,
      canon: {
        approved: canonEntries.filter((item) => item.status === "approved").length,
        proposed: canonEntries.filter((item) => item.status === "proposed").length,
        total: canonEntries.length,
      },
      artifacts,
      chapters: [],
      characters: [],
      foreshadows: [],
      agent_health: [],
      consistency: {
        open_foreshadows: 0,
        characters: 0,
        chapters: 0,
        drafted_chapters: 0,
        next_chapter_number: 1,
        warning_count: 0,
        warnings: [],
      },
      rooms: [],
    },
    workflow: {
      ...baseWorkflow,
      stage: currentRoomStage,
      rollback_summary: rollbackSummary,
    },
    room_workflows: {
      stage2_outline: {
        ...baseWorkflow,
        stage: "stage2_outline",
        rollback_summary: rollbackSummary,
      },
      stage3_director: {
        ...baseWorkflow,
        stage: "stage3_director",
        rollback_summary: rollbackSummary,
      },
    },
    acceptance_items_by_room: {
      stage2_outline: [targetItem],
      stage3_director: [sourceItem],
    },
    acceptance_summary_by_room: {
      stage2_outline: {
        room_stage: "stage2_outline",
        room_title: "Outline Room",
        total: 1,
        pending: 1,
        discussing: 0,
        review_pending: 0,
        completed: 0,
        archived: 0,
        open_items: 1,
        stage_gate_allowed: false,
        is_completed: false,
        current_item_id: "acc-target",
      },
      stage3_director: {
        room_stage: "stage3_director",
        room_title: "Director Room",
        total: 1,
        pending: 1,
        discussing: 0,
        review_pending: 0,
        completed: 0,
        archived: 0,
        open_items: 1,
        stage_gate_allowed: false,
        is_completed: false,
        current_item_id: "acc-source",
      },
    },
    project_acceptance_summary: {
      total_rooms: 2,
      completed_rooms: 0,
      all_rooms_completed: false,
      pending_room_stages: ["stage2_outline", "stage3_director"],
      current_room_stage: currentRoomStage,
      current_item_id: currentRoomStage === "stage2_outline" ? "acc-target" : "acc-source",
      room_order: ["stage2_outline", "stage3_director"],
    },
    rollback_requests: rollbackRequests,
    rollback_summary: rollbackSummary,
    activity,
    stream_preview: [],
    current_room: rooms.find((room) => room.stage === currentRoomStage) ?? rooms[0],
    rooms,
    room_members: roomMembers,
    invitable_agents: [],
    available_agents: [],
    canon_entries: canonEntries,
    artifacts,
    chapters: [],
    characters: [],
    foreshadows: [],
    trace: "",
  } as ProjectSnapshot;
}

function findAgentProfileButton(label: string): HTMLElement {
  for (const element of screen.getAllByText(label)) {
    const container = element.closest("div");
    const button = container?.parentElement?.parentElement?.querySelector("button");
    if (button instanceof HTMLElement) {
      return button;
    }
  }
  throw new Error(`Could not find agent profile button for ${label}`);
}

async function openOwnerAgentDialog(user: ReturnType<typeof userEvent.setup>, label = OWNER_LABEL) {
  await user.click(screen.getByRole("tab", { name: "Agent" }));
  await user.click(findAgentProfileButton(label));
  return screen.findByRole("dialog", { name: UI.agentDetail });
}

async function openAgentDetailSection(
  user: ReturnType<typeof userEvent.setup>,
  dialog: Awaited<ReturnType<typeof openOwnerAgentDialog>>,
  label: string | RegExp
) {
  await user.click(within(dialog).getByRole("button", { name: label }));
}

describe("ChannelDiscussion rollback interactions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listExperiencePacks).mockResolvedValue([]);
  });

  it("switches the review policy to auto per item from the checklist panel", async () => {
    const user = userEvent.setup();
    const nextSnapshot = createSnapshot();
    nextSnapshot.workflow.review_policy = { granularity: "per_item", trigger: "auto" };
    vi.mocked(updateReviewPolicy).mockResolvedValue(nextSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: /推进清单/i }));
    await user.click(screen.getByRole("button", { name: "自动逐项复核" }));

    await waitFor(() => {
      expect(updateReviewPolicy).toHaveBeenCalledWith("project-1", {
        granularity: "per_item",
        trigger: "auto",
      });
    });
  });

  it("switches the review policy to per room from the checklist panel", async () => {
    const user = userEvent.setup();
    const nextSnapshot = createSnapshot();
    nextSnapshot.workflow.review_policy = { granularity: "per_room", trigger: "manual" };
    vi.mocked(updateReviewPolicy).mockResolvedValue(nextSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: /推进清单/i }));
    await user.click(screen.getByRole("button", { name: "频道复核" }));

    await waitFor(() => {
      expect(updateReviewPolicy).toHaveBeenCalledWith("project-1", {
        granularity: "per_room",
        trigger: "manual",
      });
    });
  });

  it("requests acceptance review for the current item from the checklist panel", async () => {
    const user = userEvent.setup();
    const snapshot = createSnapshot();
    snapshot.acceptance_items_by_room.stage3_director[0] = {
      ...snapshot.acceptance_items_by_room.stage3_director[0],
      status: "review_pending",
      latest_result_id: "result-1",
      latest_result: {
        result_id: "result-1",
        item_id: "acc-source",
        result_type: "outline",
        title: "阶段结果",
        summary: "结果已经产出，等待复核。",
        content: "完整阶段结果",
        linked_canon_id: null,
        linked_artifact_id: null,
        linked_chapter_id: null,
        source_chain_id: "chain-stage3",
        source_packet_id: "packet-result",
        review_score: null,
        review_passed: null,
        review_reason: null,
        review_gaps: [],
        created_at: "2026-04-02T10:20:00Z",
      },
      results: [],
    };
    snapshot.acceptance_summary_by_room.stage3_director = {
      ...snapshot.acceptance_summary_by_room.stage3_director,
      pending: 0,
      discussing: 0,
      review_pending: 1,
      current_item_id: "acc-source",
    };

    const nextSnapshot = createSnapshot();
    vi.mocked(requestAcceptanceReview).mockResolvedValue(nextSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={snapshot}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: /推进清单/i }));
    await user.click(screen.getByRole("button", { name: "发起复核" }));

    await waitFor(() => {
      expect(requestAcceptanceReview).toHaveBeenCalledWith("project-1", "acc-source");
    });
  });

  it("requests room stage review from the checklist panel in per-room mode", async () => {
    const user = userEvent.setup();
    const snapshot = createSnapshot();
    snapshot.workflow.review_policy = { granularity: "per_room", trigger: "manual" };
    snapshot.acceptance_items_by_room.stage3_director[0] = {
      ...snapshot.acceptance_items_by_room.stage3_director[0],
      status: "completed",
      latest_result_id: "result-1",
      latest_result: {
        result_id: "result-1",
        item_id: "acc-source",
        result_type: "outline",
        title: "阶段结果",
        summary: "当前频道讨论项已经收口，可以进入频道复核。",
        content: "完整阶段结果",
        linked_canon_id: null,
        linked_artifact_id: null,
        linked_chapter_id: null,
        source_chain_id: "chain-stage3",
        source_packet_id: "packet-result",
        review_score: null,
        review_passed: null,
        review_reason: null,
        review_gaps: [],
        created_at: "2026-04-02T10:20:00Z",
      },
      results: [],
      is_current: false,
    };
    snapshot.acceptance_summary_by_room.stage3_director = {
      ...snapshot.acceptance_summary_by_room.stage3_director,
      pending: 0,
      discussing: 0,
      review_pending: 0,
      completed: 1,
      open_items: 0,
      is_completed: true,
      current_item_id: null,
    };

    const nextSnapshot = createSnapshot();
    nextSnapshot.workflow.review_policy = { granularity: "per_room", trigger: "manual" };
    nextSnapshot.workflow.room_stage_reviews = {
      stage3_director: {
        review_score: 90,
        review_passed: true,
        review_reason: "频道交接质量满足要求。",
        review_source: "acceptance_reviewer_agent",
        is_current: true,
        status: "current",
      },
    };
    vi.mocked(requestRoomStageReview).mockResolvedValue(nextSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={snapshot}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: /推进清单/i }));
    await user.click(screen.getByRole("button", { name: "发起频道复核" }));

    await waitFor(() => {
      expect(requestRoomStageReview).toHaveBeenCalledWith("project-1", "stage3_director");
    });
  });

  it("rewinds the current room conversation from a selected message", async () => {
    const user = userEvent.setup();
    const nextSnapshot = {
      ...createSnapshot(),
      conversation: [
        {
          role: "user" as const,
          content: "Keep this message",
          label: "用户",
          sender: "user",
          packet_id: "packet-keep",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
      ],
    };
    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: "chain-stage3",
      post_id: null,
      packet_id: "packet-keep",
      deleted_packet_count: 2,
      snapshot: nextSnapshot,
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    const snapshot = {
      ...createSnapshot(),
      conversation: [
        {
          role: "user" as const,
          content: "Keep this message",
          label: "用户",
          sender: "user",
          packet_id: "packet-keep",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant" as const,
          content: "Remove this later reply",
          label: OWNER_LABEL,
          sender: "director_agent",
          packet_id: "packet-remove",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    };
    const onSnapshotChange = vi.fn();

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={snapshot}
        autoRunJob={null}
        onSnapshotChange={onSnapshotChange}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getAllByRole("button", { name: /回退到这里/i })[0]);
    await user.click(screen.getByRole("button", { name: "确认回退" }));

    await waitFor(() => {
      expect(truncateChatHistory).toHaveBeenCalledWith("project-1", {
        packet_id: "packet-keep",
        chain_id: "chain-stage3",
        room_stage: "stage3_director",
      });
    });
    expect(fetchProjectSnapshot).toHaveBeenCalledWith("project-1", "stage3_director", null);
    expect(onSnapshotChange).toHaveBeenCalledWith(nextSnapshot);
  });

  it("can rewind including the selected message itself", async () => {
    const user = userEvent.setup();
    const nextSnapshot = {
      ...createSnapshot(),
      conversation: [],
    };
    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: "chain-stage3",
      post_id: null,
      packet_id: "packet-keep",
      deleted_packet_count: 2,
      snapshot: nextSnapshot,
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    const snapshot = {
      ...createSnapshot(),
      conversation: [
        {
          role: "user" as const,
          content: "Delete me too",
          label: "用户",
          sender: "user",
          packet_id: "packet-keep",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant" as const,
          content: "Remove the later reply as well",
          label: OWNER_LABEL,
          sender: "director_agent",
          packet_id: "packet-remove",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    };

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={snapshot}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getAllByRole("button", { name: /回退到这里/i })[0]);
    await user.click(screen.getByRole("checkbox", { name: /连这条消息一起删除/i }));
    await user.click(screen.getByRole("button", { name: "确认回退" }));

    await waitFor(() => {
      expect(truncateChatHistory).toHaveBeenCalledWith("project-1", {
        packet_id: "packet-keep",
        chain_id: "chain-stage3",
        room_stage: "stage3_director",
        inclusive: true,
      });
    });
  });

  it("keeps the composer empty when the user message was already persisted before a stream error", async () => {
    const user = userEvent.setup();
    const onSnapshotChange = vi.fn();
    const nextSnapshot = {
      ...createSnapshot(),
      conversation: [
        {
          role: "user" as const,
          content: "请继续推进这一轮讨论",
          label: "用户",
          sender: "user",
          packet_id: "packet-user-sent",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:02:00Z",
        },
      ],
    };

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onError?.({
        project_id: "project-1",
        chain_id: "chain-stage3",
        reply: "",
        error: "评审器中途失败",
        snapshot: nextSnapshot,
      } as never);
    });

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={onSnapshotChange}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const composer = screen.getByPlaceholderText(/直接对/i) as HTMLTextAreaElement;
    await user.type(composer, "请继续推进这一轮讨论");
    await user.click(screen.getByRole("button", { name: "发送" }));

    await waitFor(() => {
      expect(onSnapshotChange).toHaveBeenCalledWith(nextSnapshot);
    });
    expect(composer.value).toBe("");
  });

  it("sends explicit target chapter number for chapter plan checklist actions", async () => {
    const user = userEvent.setup();
    const snapshot = createSnapshot({ currentRoomStage: "stage2_outline" });
    snapshot.workflow.stage = "ready_for_detail_outline";
    snapshot.workflow.stage_gate.missing_items = ["chapter_plan.required"];
    snapshot.workflow.chapter_gate.target_chapter_number = 2;
    snapshot.project_acceptance_summary = {
      ...snapshot.project_acceptance_summary,
      current_room_stage: "stage2_outline",
      current_item_id: "acc-target",
      target_chapter_number: 2,
    };
    snapshot.room_workflows.stage2_outline = {
      ...snapshot.room_workflows.stage2_outline,
      stage: "ready_for_detail_outline",
      stage_gate: {
        ...snapshot.room_workflows.stage2_outline.stage_gate,
        missing_items: ["chapter_plan.required"],
      },
      chapter_gate: {
        ...snapshot.room_workflows.stage2_outline.chapter_gate,
        target_chapter_number: 2,
      },
    };

    const nextSnapshot = createSnapshot({ currentRoomStage: "stage2_outline" });
    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({
        project_id: "project-1",
        chain_id: "chain-stage2",
        message: "",
        status: "completed",
        error: null,
        created_at: "2026-04-02T10:00:00Z",
        updated_at: "2026-04-02T10:01:00Z",
        result: null,
        snapshot: nextSnapshot,
      } as never);
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={snapshot}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: "生成 chapter plan" }));

    await waitFor(() => {
      expect(streamChat).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          message:
            "请基于当前最新大纲、已确认设定与已完成章节进展，显式产出第 2 章的 chapter plan，并补齐章节目标、核心冲突、推进结果与质量结论。",
          chain_id: "chain-stage3",
          room_stage: "stage2_outline",
          acceptance_item_id: "acc-target",
        }),
        expect.any(Object)
      );
    });
  });

  it("sends explicit target chapter number for director notes checklist actions", async () => {
    const user = userEvent.setup();
    const snapshot = createSnapshot({ currentRoomStage: "stage3_director" });
    snapshot.workflow.stage = "ready_for_director_review";
    snapshot.workflow.stage_gate.missing_items = ["director_notes.required"];
    snapshot.workflow.chapter_gate.target_chapter_number = 2;
    snapshot.project_acceptance_summary = {
      ...snapshot.project_acceptance_summary,
      current_room_stage: "stage3_director",
      current_item_id: "acc-source",
      target_chapter_number: 2,
    };
    snapshot.room_workflows.stage3_director = {
      ...snapshot.room_workflows.stage3_director,
      stage: "ready_for_director_review",
      stage_gate: {
        ...snapshot.room_workflows.stage3_director.stage_gate,
        missing_items: ["director_notes.required"],
      },
      chapter_gate: {
        ...snapshot.room_workflows.stage3_director.chapter_gate,
        target_chapter_number: 2,
      },
    };

    const nextSnapshot = createSnapshot({ currentRoomStage: "stage3_director" });
    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({
        project_id: "project-1",
        chain_id: "chain-stage3",
        message: "",
        status: "completed",
        error: null,
        created_at: "2026-04-02T10:00:00Z",
        updated_at: "2026-04-02T10:01:00Z",
        result: null,
        snapshot: nextSnapshot,
      } as never);
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={snapshot}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: "生成 director notes" }));

    await waitFor(() => {
      expect(streamChat).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          message: "请基于当前最新状态，为第 2 章显式产出 director notes，并补齐叙事视角、节奏重点、写作约束与质量结论。",
          chain_id: "chain-stage3",
          room_stage: "stage3_director",
          acceptance_item_id: "acc-source",
        }),
        expect.any(Object)
      );
    });
  });

  it("binds the current acceptance item when sending from the room composer", async () => {
    const user = userEvent.setup();
    const nextSnapshot = createSnapshot();

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({
        project_id: "project-1",
        chain_id: "chain-stage3",
        message: "",
        status: "completed",
        error: null,
        created_at: "2026-04-02T10:00:00Z",
        updated_at: "2026-04-02T10:01:00Z",
        result: null,
        snapshot: nextSnapshot,
      } as never);
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.type(screen.getByRole("textbox"), "继续推进当前讨论项");
    await user.click(screen.getByRole("button", { name: "发送" }));

    await waitFor(() => {
      expect(streamChat).toHaveBeenCalledWith(
        "project-1",
        expect.objectContaining({
          message: "继续推进当前讨论项",
          chain_id: "chain-stage3",
          room_stage: "stage3_director",
          acceptance_item_id: "acc-source",
        }),
        expect.any(Object)
      );
    });
  });

  it("uses responsive pane heights so the composer is not covered by the sidebar below xl", () => {
    const { container } = render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const root = container.firstElementChild as HTMLElement | null;
    const centerSection = container.querySelector("section");
    const panes = Array.from(container.querySelectorAll("aside"));

    expect(root).toBeTruthy();
    expect(root?.classList.contains("max-xl:auto-rows-max")).toBe(true);
    expect(root?.classList.contains("max-xl:h-auto")).toBe(true);
    expect(root?.classList.contains("xl:grid-rows-1")).toBe(true);

    expect(centerSection).toBeTruthy();
    expect(centerSection?.classList.contains("h-full")).toBe(false);
    expect(centerSection?.classList.contains("max-xl:min-h-[40rem]")).toBe(true);
    expect(centerSection?.classList.contains("xl:h-full")).toBe(true);

    const conversationShell = container.querySelector(".max-xl\\:grid-rows-\\[24rem_auto\\]");
    expect(conversationShell).toBeTruthy();
    expect(conversationShell?.classList.contains("xl:flex-1")).toBe(true);

    expect(panes).toHaveLength(2);
    for (const pane of panes) {
      expect(pane.classList.contains("h-full")).toBe(false);
      expect(pane.classList.contains("xl:h-full")).toBe(true);
    }
  });

  it("shows tool call events in the main room feed", async () => {
    const user = userEvent.setup();

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          activity: [
            {
              id: "activity-call-1",
              packet_id: "packet-call-1",
              chain_id: "chain-stage3",
              acceptance_item_id: null,
              kind: "call",
              label: OWNER_LABEL,
              content: "save_artifact: Chapter 1 Brief",
              tool_name: "save_artifact",
              signal: "info",
              structured_content: {
                kind: "chapter_brief",
                title: "Chapter 1 Brief",
                chapter_number: 1,
              },
              timestamp: "2026-04-02T10:00:00Z",
            },
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    expect(screen.getAllByText(/save_artifact/i).length).toBeGreaterThan(0);

    await user.click(screen.getByRole("button", { name: "展开" }));

    expect(screen.getByText("kind")).toBeTruthy();
    expect(screen.getByText("chapter_brief")).toBeTruthy();
    expect(screen.getByText("title")).toBeTruthy();
    expect(screen.getByText("Chapter 1 Brief")).toBeTruthy();
  });

  it("shows where a tool result was written after expanding the event card", async () => {
    const user = userEvent.setup();

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          activity: [
            {
              id: "activity-response-1",
              packet_id: "packet-response-1",
              chain_id: "chain-stage3",
              acceptance_item_id: "acc-source",
              kind: "response",
              label: OWNER_LABEL,
              content: "save_acceptance_result completed",
              tool_name: "save_acceptance_result",
              signal: "tool",
              structured_content: {
                item_id: "acc-source",
                result_id: "result-1",
                linked_artifact_id: "artifact-1",
              },
              timestamp: "2026-04-02T10:00:00Z",
            },
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: "展开" }));

    expect(screen.getByText("讨论项")).toBeTruthy();
    expect(screen.getByText(/右侧“讨论项 \/ 验收项”/)).toBeTruthy();
    expect(screen.getByText("产物")).toBeTruthy();
    expect(screen.getAllByText(/artifact-1/).length).toBeGreaterThan(0);
  });

  it("shows content network write location for content document tools", async () => {
    const user = userEvent.setup();

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          activity: [
            {
              id: "activity-response-content-doc",
              packet_id: "packet-response-content-doc",
              chain_id: "chain-stage2",
              acceptance_item_id: null,
              kind: "response",
              label: OWNER_LABEL,
              content: "save_production_doc completed",
              tool_name: "save_production_doc",
              signal: "tool",
              structured_content: {
                document_id: "content-doc-1",
                family: "production_doc",
                doc_type: "chapter_plan",
                current_revision_id: "rev-1",
                legacy_projection: {
                  artifact: {
                    artifact_id: "artifact-9",
                    title: "Chapter 1 Plan",
                  },
                },
              },
              timestamp: "2026-04-02T10:00:00Z",
            },
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const expandButton = screen.getAllByRole("button").find((button) => button.textContent?.includes("展开"));
    expect(expandButton).toBeTruthy();
    await user.click(expandButton!);

    expect(screen.getByText("内容文档")).toBeTruthy();
    expect(screen.getByText(/统一内容网络/)).toBeTruthy();
    expect(screen.getAllByText(/content-doc-1/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/artifact-9/).length).toBeGreaterThan(0);
  });

  it("shows completion status instead of a fake write target for complete_acceptance_item", async () => {
    const user = userEvent.setup();

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          activity: [
            {
              id: "activity-response-complete-item",
              packet_id: "packet-response-complete-item",
              chain_id: "chain-stage1",
              acceptance_item_id: "acc-42",
              kind: "response",
              label: OWNER_LABEL,
              content: "complete_acceptance_item completed",
              tool_name: "complete_acceptance_item",
              signal: "tool",
              structured_content: {
                item_id: "acc-42",
                active_room_stage: "stage2_outline",
              },
              timestamp: "2026-04-02T10:00:00Z",
            },
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const expandButton = screen.getAllByRole("button").find((button) => button.textContent?.includes("展开"));
    expect(expandButton).toBeTruthy();
    await user.click(expandButton!);

    expect(screen.getByText("讨论项状态")).toBeTruthy();
    expect(screen.getByText(/当前讨论项已完成/)).toBeTruthy();
    expect(screen.queryByText(/可在右侧“讨论项 \/ 验收项”查看/)).toBeNull();
  });

  it("shows a pending assistant placeholder as soon as the message starts sending", async () => {
    const user = userEvent.setup();
    let releaseStream: (() => void) | null = null;

    vi.mocked(streamChat).mockImplementation(
      () =>
        new Promise<void>((resolve) => {
          releaseStream = resolve;
        })
    );

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const composer = screen.getByRole("textbox");
    await user.type(composer, "check pending feedback");
    await user.click(screen.getByRole("button", { name: /发送/ }));

    expect(await screen.findByText(`${OWNER_LABEL} 正在整理回复`)).toBeTruthy();

    releaseStream?.();
  });

  it("hides the pending placeholder once preview snapshot already contains the final assistant reply", async () => {
    const user = userEvent.setup();

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onUpdate?.({
        project_id: "project-1",
        chain_id: "chain-stage3",
        reply: "",
        preview: {
          ...createSnapshot(),
          conversation: [
            {
              role: "user" as const,
              content: "check pending feedback",
              label: "用户",
              sender: "user",
              packet_id: "packet-user",
              chain_id: "chain-stage3",
              acceptance_item_id: null,
              timestamp: "2026-04-02T10:00:00Z",
            },
            {
              role: "assistant" as const,
              content: "final streamed answer that is already visible",
              label: OWNER_LABEL,
              sender: "director_agent",
              packet_id: "packet-assistant",
              chain_id: "chain-stage3",
              acceptance_item_id: null,
              timestamp: "2026-04-02T10:01:00Z",
            },
          ],
          stream_preview: [],
        },
      } as never);
      return new Promise<void>(() => {});
    });

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const composer = screen.getByRole("textbox");
    await user.type(composer, "check pending feedback");
    await user.click(screen.getByRole("button", { name: "发送" }));

    expect(await screen.findByText("final streamed answer that is already visible")).toBeTruthy();
    expect(screen.queryByText(`${OWNER_LABEL} 姝ｅ湪鏁寸悊鍥炲`)).toBeNull();
  });

  it("can regenerate an assistant reply", async () => {
    const user = userEvent.setup();
    const nextSnapshot = {
      ...createSnapshot(),
      conversation: [
        {
          role: "user" as const,
          content: "Please answer again.",
          label: "用户",
          sender: "user",
          packet_id: "packet-user",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant" as const,
          content: "A regenerated reply",
          label: OWNER_LABEL,
          sender: "director_agent",
          packet_id: "packet-new-reply",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    };
    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: "chain-stage3",
      packet_id: "packet-user",
      deleted_packet_count: 1,
      snapshot: {
        ...createSnapshot(),
        conversation: [
          {
            role: "user" as const,
            content: "Please answer again.",
            label: "鐢ㄦ埛",
            sender: "user",
            packet_id: "packet-user",
            chain_id: "chain-stage3",
            acceptance_item_id: null,
            timestamp: "2026-04-02T10:00:00Z",
          },
        ],
      },
    } as never);
    vi.mocked(streamRegenerateChatReply).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({
        project_id: "project-1",
        chain_id: "chain-stage3",
        message: "",
        status: "completed",
        error: null,
        created_at: "2026-04-02T10:00:00Z",
        updated_at: "2026-04-02T10:01:00Z",
        result: null,
        snapshot: nextSnapshot,
      } as never);
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    const snapshot = {
      ...createSnapshot(),
      conversation: [
        {
          role: "user" as const,
          content: "Please answer again.",
          label: "用户",
          sender: "user",
          packet_id: "packet-user",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant" as const,
          content: "Original reply",
          label: OWNER_LABEL,
          sender: "director_agent",
          packet_id: "packet-reply",
          chain_id: "chain-stage3",
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    };

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={snapshot}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: "从这里重新回答" }));
    await user.click(screen.getByRole("button", { name: "确认重新回答" }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "纭閲嶆柊鍥炵瓟" })).toBeNull();
      expect(truncateChatHistory).toHaveBeenCalledWith("project-1", {
        packet_id: "packet-user",
        chain_id: "chain-stage3",
        room_stage: "stage3_director",
      });
      expect(streamRegenerateChatReply).toHaveBeenCalledWith(
        "project-1",
        {
          packet_id: "packet-user",
          chain_id: "chain-stage3",
          room_stage: "stage3_director",
        },
        expect.any(Object)
      );
    });
  });

  it("opens rollback detail dialog from an active rollback card and can jump to the repair room", async () => {
    const user = userEvent.setup();
    const onActivateRoom = vi.fn().mockResolvedValue(undefined);
    const rollback = createRollbackRequest();

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({ rollbackRequests: [rollback] })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={onActivateRoom}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getAllByRole("button", { name: UI.viewRollbackDetail })[0]);

    const dialog = await screen.findByRole("dialog", { name: UI.rollbackDetail });
    expect(within(dialog).getAllByText("Director Room -> Outline Room").length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText(DEFAULT_ROLLBACK_REASON).length).toBeGreaterThan(0);
    expect(within(dialog).getByText(DEFAULT_ROLLBACK_FIX)).toBeTruthy();
    expect(within(dialog).getByText("Source issue")).toBeTruthy();
    expect(within(dialog).getByText("Repair task")).toBeTruthy();

    await user.click(within(dialog).getByRole("button", { name: UI.jumpToRepairRoom }));

    await waitFor(() => {
      expect(onActivateRoom).toHaveBeenCalledWith("stage2_outline");
    });
  });

  it("shows resolved rollback history even when there are no open rollback requests", async () => {
    const user = userEvent.setup();
    const resolvedNote = "Upstream repair is complete and downstream work can resume.";
    const resolvedRequest = createRollbackRequest({
      rollback_id: "rollback-resolved",
      status: "resolved",
      severity: "soft",
      resolution_note: resolvedNote,
      resolved_at: "2026-04-02T11:00:00Z",
    });

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          rollbackRequests: [resolvedRequest],
          rollbackSummary: {
            total: 1,
            open_total: 0,
            open_hard: 0,
            open_soft: 0,
            blocking_room_stages: [],
            blocking_target_room_stage: null,
          },
        })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    expect(screen.getByText(UI.noOpenRollbackHistory)).toBeTruthy();
    expect(screen.getByText(resolvedNote)).toBeTruthy();

    await user.click(screen.getByText("Director Room -> Outline Room"));

    const dialog = await screen.findByRole("dialog", { name: UI.rollbackDetail });
    expect(within(dialog).getByText(UI.resolutionNote)).toBeTruthy();
    expect(within(dialog).getByText(resolvedNote)).toBeTruthy();
    expect(within(dialog).getByText(UI.resolved)).toBeTruthy();
  });

  it("shows agent prompt, optimizer, and resource details, then switches resource detail on click", async () => {
    const user = userEvent.setup();

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          rollbackRequests: [],
          rollbackSummary: {
            total: 0,
            open_total: 0,
            open_hard: 0,
            open_soft: 0,
            blocking_room_stages: [],
            blocking_target_room_stage: null,
          },
          roomMembers: [
            createAgentMember({
              label: OWNER_LABEL,
              description: "Coordinates execution and staffing for the active room.",
              effective_system_prompt:
                "You are the chief director. Check collaborators before answering alone on multi-domain work.",
              base_prompt_supplement:
                "[Base Prompt Supplement]\nKeep the stable role contract explicit before applying project-level adjustments.",
              base_prompt_supplement_source: "base_prompt_curator",
              base_prompt_supplement_updated_at: "2026-04-02T10:39:00Z",
              base_prompt_reviews: [
                {
                  proposal_id: "base-proposal-1",
                  layer: "base_prompt_review",
                  status: "applied",
                  summary: "Repeated prompt drift was promoted into a curated base-prompt review.",
                  reason: "Role-wide instruction drift should be fixed in the curated base prompt layer.", /*
                  source_family_labels: ["鎻愮ず璇嶄笌鎸囦护绋冲畾鎬?],
                  */
                  source_family_labels: ["Prompt Stability"],
                  recommendation_summaries: ["Keep the stable instruction order explicit in the base role contract."],
                  suggested_prompt_lines: [
                    "Keep the stable role contract explicit before applying project-level adjustments.",
                  ],
                  selected_prompt_lines: [
                    "Keep the stable role contract explicit before applying project-level adjustments.",
                  ],
                  applied_prompt_lines: [
                    "Keep the stable role contract explicit before applying project-level adjustments.",
                  ],
                  applied_patch_text:
                    "[Base Prompt Supplement]\nKeep the stable role contract explicit before applying project-level adjustments.",
                  optimizer_source: "agent_optimizer_layer",
                  created_at: "2026-04-02T10:38:00Z",
                  updated_at: "2026-04-02T10:39:00Z",
                  reviewed_at: "2026-04-02T10:39:00Z",
                  review_source: "base_prompt_curator",
                },
              ],
              prompt_patch:
                "[Project Prompt Patch]\nKeep staffing decisions visible in the room before major execution.",
              prompt_patch_source: "agent_optimizer_agent",
              prompt_patch_updated_at: "2026-04-02T10:40:00Z",
              experience_pack_source: "manual_curator",
              experience_pack_updated_at: "2026-04-02T10:41:00Z",
              experience_packs: [
                {
                  name: "owner_collaboration_first",
                  title: "Collaboration First",
                  description: "Check existing collaborators before answering alone.",
                  content:
                    "# Collaboration First\n\nWhen a task crosses multiple domains, inspect the current collaborators before answering alone.",
                  source: "active",
                },
              ],
              optimizer_report_source: "agent_optimizer_layer",
              optimizer_report_updated_at: "2026-04-02T10:42:00Z",
              optimizer_report: {
                optimizer_type: "independent_rule_layer_v1",
                prompt_patch_status: "updated",
                execution_summary: {
                  executor_type: "selective_auto_apply_v1",
                  applied_layers: ["project_patch"],
                  review_required_layers: ["code", "human"],
                },
                low_score_summary: {
                  low_score_count: 3,
                  repeated_family_count: 2,
                },
                input_summary: {
                  current_prompt_chars: 1280,
                },
                recommendations_by_target: {
                  agent: [
                    {
                      target: "agent",
                      priority: "high",
                      family: "collaboration",
                      family_label: "协作触发与补位判断",
                      summary: "Check current collaborators before handling multi-domain work alone.",
                      rationale: "The same collaboration issue appeared repeatedly.",
                      repeat_count: 2,
                    },
                  ],
                  code: [
                    {
                      target: "code",
                      priority: "high",
                      family: "collaboration",
                      family_label: "协作触发与补位判断",
                      summary: "Add silent collaboration skip detection.",
                      rationale: "The runtime only sees explicit collaboration moves today.",
                      repeat_count: 2,
                    },
                  ],
                  human: [
                    {
                      target: "human",
                      priority: "medium",
                      family: "knowledge",
                      family_label: "知识、经验与方法论缺口",
                      summary: "Add a few-shot methodology example for this task family.",
                      rationale: "This still needs explicit operational guidance.",
                      repeat_count: 2,
                    },
                  ],
                },
                layer_proposals: [
                  {
                    layer: "project_patch",
                    mode: "auto_apply",
                    status: "applied",
                    summary: "Promote repeated agent-level rules into the project prompt patch.",
                    reason: "Project-local fixes can still be auto-applied at the prompt-patch layer.",
                    source_family_labels: ["协作触发与补位判断"],
                    recommendation_summaries: [
                      "Check current collaborators before handling multi-domain work alone.",
                    ],
                    applied_at: "2026-04-02T10:42:00Z",
                  },
                  {
                    layer: "code",
                    mode: "review_required",
                    status: "review_required",
                    summary: "Repeated low-score findings suggest a runtime or product-code follow-up.",
                    reason: "Some gaps are better fixed in tooling or workflow than prompt edits.",
                    source_family_labels: ["协作触发与补位判断"],
                    recommendation_summaries: ["Add silent collaboration skip detection."],
                  },
                ],
                issue_families: [
                  {
                    family: "collaboration",
                    label: "协作触发与补位判断",
                    repeat_count: 2,
                    average_score: 68,
                    severity: "high",
                    evidence: [
                      {
                        evaluation_id: "evaluation-1",
                        score: 68,
                        created_at: "2026-04-02T09:30:00Z",
                        weaknesses_excerpt: "Does not staff early enough.",
                        recommendations_excerpt: "Check collaborators before answering alone.",
                      },
                    ],
                  },
                ],
              },
              governance_signals: {
                source: "runtime_history",
                target_agent_name: "director_agent",
                target_room_stages: ["stage3_director"],
                packet_scan_count: 18,
                relevant_packet_count: 7,
                tool_calls: {
                  ensure_specialist_agent: 2,
                  invite_agent_to_room: 1,
                },
                negative_outcomes: {
                  review_rejected: 1,
                  rollback_received_total: 2,
                },
              },
              governance_signals_updated_at: "2026-04-02T10:41:00Z",
              permissions: {
                tool_permissions: ["review_story_state", "ensure_specialist_agent"],
                tool_details: [
                  {
                    name: "review_story_state",
                    description: "Review the current story state and identify continuity risks.",
                    parameters: {
                      type: "object",
                      properties: {
                        room_stage: {
                          type: "string",
                          description: "Optional room stage to focus on.",
                          enum: ["stage1_world", "stage2_outline", "stage3_director"],
                        },
                      },
                      required: [],
                    },
                  },
                  {
                    name: "ensure_specialist_agent",
                    description: "Estimate complexity and staff specialists when needed.",
                    parameters: {
                      type: "object",
                      properties: {
                        room_stage: {
                          type: "string",
                          description: "Target room stage.",
                          enum: ["stage1_world", "stage2_outline", "stage3_director"],
                        },
                        request: {
                          type: "string",
                          description: "The actual task request or discussion prompt.",
                        },
                        expected_output_chars: {
                          type: "integer",
                          description: "Estimated output size.",
                        },
                        force: {
                          type: "boolean",
                          description: "Force staffing below threshold.",
                        },
                      },
                      required: ["room_stage", "request"],
                    },
                  },
                ],
                delegation_permissions: ["chapter_writer_agent"],
                readable_resources: [
                  {
                    key: "canon_entries",
                    label: "Canon Entries",
                    description: "Inspect approved world-building rules.",
                    scope: "project",
                    resource_kind: "canon",
                    supports_detail: true,
                    detail_key: "canon_entries",
                  },
                  {
                    key: "artifacts",
                    label: "Project Artifacts",
                    description: "Inspect outlines, plans, and drafts.",
                    scope: "project",
                    resource_kind: "artifact",
                    supports_detail: true,
                    detail_key: "artifacts",
                  },
                ],
                writable_resources: [],
                file_access_scope: ["Structured project data only"],
                permission_note: "Cards below open the latest project context for this agent.",
              },
            }),
          ],
          canonEntries: [
            {
              canon_id: "canon-1",
              project_id: "project-1",
              category: "World",
              title: "Empire Law",
              content: "Only the imperial family can activate the gate network.",
              status: "approved",
              source_chain_id: null,
              source_packet_id: null,
              version: 1,
              created_at: "2026-04-02T08:00:00Z",
              updated_at: "2026-04-02T08:30:00Z",
            },
          ],
          artifacts: [
            {
              artifact_id: "artifact-1",
              project_id: "project-1",
              kind: "outline",
              title: "Chapter One Outline",
              content: "Establish the power map before escalating the conflict.",
              version: 1,
              source_chain_id: null,
              source_packet_id: null,
              created_by: "director_agent",
              chapter_number: null,
              volume_number: null,
              room_stage: "stage3_director",
              metadata: {},
              created_at: "2026-04-02T09:00:00Z",
            },
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const dialog = await openOwnerAgentDialog(user, OWNER_LABEL);

    await user.click(within(dialog).getByRole("button", { name: /ensure_specialist_agent/i }));
    expect(within(dialog).getByText("工具详情")).toBeTruthy();
    expect(within(dialog).getByText("根据任务复杂度评估是否需要专项协作者，并在需要时自动补齐。")).toBeTruthy();
    expect(within(dialog).getByText("room_stage")).toBeTruthy();
    expect(within(dialog).getByText("request")).toBeTruthy();
    expect(within(dialog).getAllByText("必填").length).toBeGreaterThan(0);
    expect(within(dialog).getByText("stage3_director / 阶段三·章节导演")).toBeTruthy();

    await openAgentDetailSection(user, dialog, /基础 Prompt 复核/);
    expect(within(dialog).getByText("base_prompt_curator")).toBeTruthy();
    expect(within(dialog).getAllByText(/stable role contract explicit/i).length).toBeGreaterThan(0);
    await openAgentDetailSection(user, dialog, /项目优化补丁/);
    expect(within(dialog).getByText(UI.projectPatch)).toBeTruthy();
    expect(within(dialog).getByText(/Keep staffing decisions visible in the room/)).toBeTruthy();
    await openAgentDetailSection(user, dialog, /经验包\s*\/\s*方法论/);
    expect(within(dialog).getByText(UI.experienceLayer)).toBeTruthy();
    expect(within(dialog).getByText("Collaboration First")).toBeTruthy();
    await openAgentDetailSection(user, dialog, /独立优化层报告/);
    expect(within(dialog).getByText(UI.optimizerReport)).toBeTruthy();
    expect(within(dialog).getAllByText("agent_optimizer_layer").length).toBeGreaterThan(0);
    expect(within(dialog).getByText(UI.optimizerLayerProposal)).toBeTruthy();
    expect(within(dialog).getByText(UI.projectPatchLayer)).toBeTruthy();
    expect(within(dialog).getByText(UI.appliedStatus)).toBeTruthy();
    expect(within(dialog).getByText(UI.codeLayer)).toBeTruthy();
    expect(within(dialog).getByText(UI.codeRoute)).toBeTruthy();
    expect(within(dialog).getAllByText(/silent collaboration skip/i).length).toBeGreaterThan(0);
    await openAgentDetailSection(user, dialog, /协作治理信号/);
    expect(within(dialog).getByText(UI.governanceSignals)).toBeTruthy();
    expect(within(dialog).getByText("补专用协作者 2")).toBeTruthy();
    expect(within(dialog).getByText("邀请进频道 1")).toBeTruthy();
    expect(within(dialog).getByText("review 未通过 1")).toBeTruthy();
    expect(within(dialog).getByText("收到 rollback 2")).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: /Canon Entries/i }));
    expect(await within(dialog).findByText("Empire Law")).toBeTruthy();

    await user.click(within(dialog).getByRole("button", { name: /Project Artifacts/i }));

    await waitFor(() => {
      expect(within(dialog).getByText("Chapter One Outline")).toBeTruthy();
    });
    expect(within(dialog).queryByText("Empire Law")).toBeNull();
  });

  it("allows manually curating experience packs from agent detail", async () => {
    const user = userEvent.setup();
    const onSnapshotChange = vi.fn();
    const updatedSnapshot = createSnapshot({
      rollbackRequests: [],
      rollbackSummary: {
        total: 0,
        open_total: 0,
        open_hard: 0,
        open_soft: 0,
        blocking_room_stages: [],
        blocking_target_room_stage: null,
      },
      roomMembers: [
        createAgentMember({
          experience_pack_source: "manual_curator",
          experience_pack_updated_at: "2026-04-02T11:00:00Z",
          experience_packs: [
            {
              name: "acceptance_evidence_gate",
              title: "Acceptance Evidence Gate",
              description: "Require concrete evidence before calling work done.",
              content:
                "# Acceptance Evidence Gate\n\nBefore completion, cite the artifact, review signal, or checklist result that proves the work passed.",
              source: "active",
            },
          ],
        }),
      ],
    });

    vi.mocked(listExperiencePacks).mockResolvedValue([
      {
        name: "acceptance_evidence_gate",
        title: "Acceptance Evidence Gate",
        description: "Require concrete evidence before calling work done.",
        content:
          "# Acceptance Evidence Gate\n\nBefore completion, cite the artifact, review signal, or checklist result that proves the work passed.",
        source: "builtin",
      },
    ]);
    vi.mocked(updateAgentExperiencePacks).mockResolvedValue(updatedSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          rollbackRequests: [],
          rollbackSummary: {
            total: 0,
            open_total: 0,
            open_hard: 0,
            open_soft: 0,
            blocking_room_stages: [],
            blocking_target_room_stage: null,
          },
          roomMembers: [createAgentMember()],
        })}
        autoRunJob={null}
        onSnapshotChange={onSnapshotChange}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const dialog = await openOwnerAgentDialog(user);
    await openAgentDetailSection(user, dialog, /经验包\s*\/\s*方法论/);
    const packButton = await within(dialog).findByRole("button", { name: /Acceptance Evidence Gate/i });

    await user.click(packButton);
    await user.click(within(dialog).getByRole("button", { name: UI.saveToAgent }));

    await waitFor(() => {
      expect(updateAgentExperiencePacks).toHaveBeenCalledWith("project-1", "agent-owner", {
        packNames: ["acceptance_evidence_gate"],
        replace: true,
        source: "manual_curator",
      });
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(updatedSnapshot);
  });

  it("allows reviewing and applying an optimizer experience-pack proposal", async () => {
    const user = userEvent.setup();
    const onSnapshotChange = vi.fn();
    const updatedSnapshot = createSnapshot({
      rollbackRequests: [],
      rollbackSummary: {
        total: 0,
        open_total: 0,
        open_hard: 0,
        open_soft: 0,
        blocking_room_stages: [],
        blocking_target_room_stage: null,
      },
      roomMembers: [
        createAgentMember({
          experience_packs: [
            {
              name: "structured_methodology_checklist",
              title: "Structured Methodology Checklist",
              description: "Use a reusable checklist before execution.",
              content:
                "# Structured Methodology Checklist\n\nList the method steps before executing the task.",
              source: "active",
            },
          ],
          experience_pack_reviews: [
            {
              proposal_id: "proposal-1",
              layer: "experience_pack",
              status: "applied",
              summary: "Repeated knowledge or methodology gaps were promoted into an experience-pack proposal.",
              reason: "This issue family points to missing reusable heuristics, checklists, or few-shot guidance.",
              source_family_labels: ["知识、经验与方法论缺口"],
              recommendation_summaries: ["Add reusable knowledge and checklist guidance before the next run."],
              suggested_pack_names: ["structured_methodology_checklist"],
              selected_pack_names: ["structured_methodology_checklist"],
              applied_pack_names: ["structured_methodology_checklist"],
              optimizer_source: "agent_optimizer_layer",
              created_at: "2026-04-02T09:00:00Z",
              updated_at: "2026-04-02T09:05:00Z",
              reviewed_at: "2026-04-02T09:05:00Z",
              review_source: "manual_curator",
            },
          ],
        }),
      ],
    });

    vi.mocked(listExperiencePacks).mockResolvedValue([
      {
        name: "structured_methodology_checklist",
        title: "Structured Methodology Checklist",
        description: "Use a reusable checklist before execution.",
        content: "# Structured Methodology Checklist\n\nList the method steps before executing the task.",
        source: "builtin",
      },
      {
        name: "owner_collaboration_first",
        title: "Collaboration First",
        description: "Check collaborators before answering alone.",
        content: "# Collaboration First\n\nCheck collaborators before answering alone.",
        source: "builtin",
      },
    ]);
    vi.mocked(reviewAgentExperiencePackProposal).mockResolvedValue(updatedSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          rollbackRequests: [],
          rollbackSummary: {
            total: 0,
            open_total: 0,
            open_hard: 0,
            open_soft: 0,
            blocking_room_stages: [],
            blocking_target_room_stage: null,
          },
          roomMembers: [
            createAgentMember({
              experience_pack_reviews: [
                {
                  proposal_id: "proposal-1",
                  layer: "experience_pack",
                  status: "pending_review",
                  summary:
                    "Repeated knowledge or methodology gaps should be extracted into a reusable experience pack.",
                  reason:
                    "This issue family points to missing reusable heuristics, checklists, or few-shot guidance.",
                  source_family_labels: ["知识、经验与方法论缺口"],
                  recommendation_summaries: [
                    "Add reusable knowledge and checklist guidance before the next run.",
                  ],
                  suggested_pack_names: ["structured_methodology_checklist"],
                  selected_pack_names: ["structured_methodology_checklist"],
                  applied_pack_names: [],
                  optimizer_source: "agent_optimizer_layer",
                  created_at: "2026-04-02T09:00:00Z",
                  updated_at: "2026-04-02T09:00:00Z",
                },
              ],
            }),
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={onSnapshotChange}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const dialog = await openOwnerAgentDialog(user);
    await openAgentDetailSection(user, dialog, /经验包\s*\/\s*方法论/);
    expect(await within(dialog).findByText(UI.pendingReview)).toBeTruthy();
    expect(within(dialog).getAllByText("Structured Methodology Checklist").length).toBeGreaterThan(0);

    await user.click(within(dialog).getByRole("button", { name: UI.reviewAndApply }));

    await waitFor(() => {
      expect(reviewAgentExperiencePackProposal).toHaveBeenCalledWith("project-1", "agent-owner", "proposal-1", {
        decision: "apply",
        packNames: ["structured_methodology_checklist"],
        source: "manual_curator",
      });
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(updatedSnapshot);
  });

  it("allows reviewing and applying an optimizer base-prompt proposal", async () => {
    const user = userEvent.setup();
    const onSnapshotChange = vi.fn();
    const appliedLine = "Keep the stable role contract explicit before applying project-level adjustments.";
    const updatedSnapshot = createSnapshot({
      rollbackRequests: [],
      rollbackSummary: {
        total: 0,
        open_total: 0,
        open_hard: 0,
        open_soft: 0,
        blocking_room_stages: [],
        blocking_target_room_stage: null,
      },
      roomMembers: [
        createAgentMember({
          base_prompt_supplement: `[Base Prompt Supplement]\n${appliedLine}`,
          base_prompt_supplement_source: "manual_curator",
          base_prompt_supplement_updated_at: "2026-04-02T09:05:00Z",
          base_prompt_reviews: [
            {
              proposal_id: "base-proposal-1",
              layer: "base_prompt_review",
              status: "applied",
              summary: "Repeated prompt drift was promoted into a curated base-prompt review.",
              reason: "Role-wide instruction drift should be fixed in the curated base prompt layer.", /*
              source_family_labels: ["鎻愮ず璇嶄笌鎸囦护绋冲畾鎬?],
              */
              source_family_labels: ["Prompt Stability"],
              recommendation_summaries: ["Keep the stable instruction order explicit in the base role contract."],
              suggested_prompt_lines: [appliedLine],
              selected_prompt_lines: [appliedLine],
              applied_prompt_lines: [appliedLine],
              applied_patch_text: `[Base Prompt Supplement]\n${appliedLine}`,
              optimizer_source: "agent_optimizer_layer",
              created_at: "2026-04-02T09:00:00Z",
              updated_at: "2026-04-02T09:05:00Z",
              reviewed_at: "2026-04-02T09:05:00Z",
              review_source: "manual_curator",
            },
          ],
        }),
      ],
    });

    vi.mocked(reviewAgentBasePromptProposal).mockResolvedValue(updatedSnapshot);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot({
          rollbackRequests: [],
          rollbackSummary: {
            total: 0,
            open_total: 0,
            open_hard: 0,
            open_soft: 0,
            blocking_room_stages: [],
            blocking_target_room_stage: null,
          },
          roomMembers: [
            createAgentMember({
              base_prompt_reviews: [
                {
                  proposal_id: "base-proposal-1",
                  layer: "base_prompt_review",
                  status: "pending_review",
                  summary: "Repeated prompt drift should be reviewed in the curated base prompt layer.",
                  reason: "Role-wide instruction drift should be fixed in the curated base prompt layer.", /*
                  source_family_labels: ["鎻愮ず璇嶄笌鎸囦护绋冲畾鎬?],
                  */
                  source_family_labels: ["Prompt Stability"],
                  recommendation_summaries: ["Keep the stable instruction order explicit in the base role contract."],
                  suggested_prompt_lines: [appliedLine],
                  selected_prompt_lines: [appliedLine],
                  applied_prompt_lines: [],
                  optimizer_source: "agent_optimizer_layer",
                  created_at: "2026-04-02T09:00:00Z",
                  updated_at: "2026-04-02T09:00:00Z",
                },
              ],
            }),
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={onSnapshotChange}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    const dialog = await openOwnerAgentDialog(user);
    await openAgentDetailSection(user, dialog, /基础 Prompt 复核/);
    expect(await within(dialog).findByText("agent_optimizer_layer")).toBeTruthy();
    expect(within(dialog).getAllByText(appliedLine).length).toBeGreaterThan(0);

    await user.click(within(dialog).getByRole("button", { name: UI.reviewAndApply }));

    await waitFor(() => {
      expect(reviewAgentBasePromptProposal).toHaveBeenCalledWith("project-1", "agent-owner", "base-proposal-1", {
        decision: "apply",
        promptLines: [appliedLine],
        source: "manual_curator",
      });
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(updatedSnapshot);
  });
});
