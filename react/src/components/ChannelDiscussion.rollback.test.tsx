// @vitest-environment jsdom

import "@/test/setup";

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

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
  reorderAcceptanceItems: vi.fn(),
  reorderRooms: vi.fn(),
  reopenAcceptanceItem: vi.fn(),
  restoreAcceptanceItem: vi.fn(),
  streamChat: vi.fn(),
  updateAcceptanceItem: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

const baseWorkflow: WorkflowState = {
  stage: "stage3_director",
  approved_canon: 0,
  proposed_canon: 0,
  artifacts: [],
  recommended_action: "继续处理当前频道事项",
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

function createRoom(stage: string, title: string, chainId: string): Room {
  return {
    room_id: `room-${stage}`,
    project_id: "project-1",
    stage,
    title,
    description: `${title}说明`,
    owner_agent_id: "agent-owner",
    owner_agent_name: "director_agent",
    owner_agent_label: "导演",
    chain_id: chainId,
    chain_aliases: [],
    latest_activity_at: "2026-04-01T10:00:00Z",
    latest_activity_preview: `${title}最新动态`,
    status: "active",
    sort_order: 0,
    created_at: "2026-04-01T08:00:00Z",
    updated_at: "2026-04-01T10:00:00Z",
  };
}

function createAcceptanceItem(itemId: string, roomStage: string, title: string, sourceType: AcceptanceItem["source_type"] = "custom"): AcceptanceItem {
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
    created_at: "2026-04-01T08:00:00Z",
    updated_at: "2026-04-01T09:00:00Z",
  };
}

function createRollbackRequest(overrides: Partial<RollbackRequest> = {}): RollbackRequest {
  return {
    rollback_id: overrides.rollback_id ?? "rollback-1",
    project_id: "project-1",
    source_room_stage: overrides.source_room_stage ?? "stage3_director",
    target_room_stage: overrides.target_room_stage ?? "stage2_outline",
    severity: overrides.severity ?? "hard",
    reason: overrides.reason ?? "第二阶段还没补齐关键伏笔，当前章节推进会断层。",
    expected_fix: overrides.expected_fix ?? "把世界观伏笔和角色动机先补完整，再回到章节推进。",
    status: overrides.status ?? "open",
    source_acceptance_item_id: overrides.source_acceptance_item_id ?? "acc-source",
    target_acceptance_item_id: overrides.target_acceptance_item_id ?? "acc-target",
    source_chain_id: overrides.source_chain_id ?? "chain-stage3",
    source_packet_id: overrides.source_packet_id ?? "packet-1",
    resolution_note: overrides.resolution_note ?? null,
    created_at: overrides.created_at ?? "2026-04-01T10:00:00Z",
    updated_at: overrides.updated_at ?? "2026-04-01T10:30:00Z",
    resolved_at: overrides.resolved_at ?? null,
  };
}

function createSnapshot(options?: {
  currentRoomStage?: string;
  rollbackRequests?: RollbackRequest[];
  rollbackSummary?: RollbackSummary;
}): ProjectSnapshot {
  const rooms = [
    createRoom("stage2_outline", "细纲频道", "chain-stage2"),
    createRoom("stage3_director", "章节频道", "chain-stage3"),
  ];
  const currentRoomStage = options?.currentRoomStage ?? "stage3_director";
  const rollbackRequests = options?.rollbackRequests ?? [createRollbackRequest()];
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
  const sourceItem = createAcceptanceItem("acc-source", "stage3_director", "补齐下游发现的问题");
  const targetItem = createAcceptanceItem("acc-target", "stage2_outline", "回补上游伏笔", "rollback");

  return {
    project: {
      project_id: "project-1",
      title: "测试项目",
      genre: "科幻",
      premise: "用于测试回退 UI。",
      status: "active",
      created_at: "2026-04-01T08:00:00Z",
      updated_at: "2026-04-01T10:30:00Z",
    },
    chain_id: "chain-stage3",
    provider: "test",
    model: "test-model",
    provider_source: "test",
    conversation: [],
    summary: {
      project: null,
      canon: {
        approved: 0,
        proposed: 0,
        total: 0,
      },
      artifacts: [],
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
        room_title: "细纲频道",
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
        room_title: "章节频道",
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
    activity: [],
    stream_preview: [],
    current_room: rooms.find((room) => room.stage === currentRoomStage) ?? rooms[0],
    rooms,
    room_members: [
      {
        agent_id: "agent-owner",
        project_id: "project-1",
        name: "director_agent",
        label: "导演",
        description: "当前频道 owner",
        kind: "owner",
        source: "system",
        status: "active",
        system_prompt: null,
        effective_system_prompt: null,
        permissions: null,
        metadata: {},
        created_at: "2026-04-01T08:00:00Z",
        updated_at: "2026-04-01T08:00:00Z",
      },
    ],
    invitable_agents: [],
    available_agents: [],
    canon_entries: [],
    artifacts: [],
    chapters: [],
    characters: [],
    foreshadows: [],
    trace: "",
  } as ProjectSnapshot;
}

describe("ChannelDiscussion rollback interactions", () => {
  it("opens rollback detail dialog from an active rollback card and can jump to the repair room", async () => {
    const user = userEvent.setup();
    const onActivateRoom = vi.fn().mockResolvedValue(undefined);

    render(
      <ChannelDiscussion
        projectId="project-1"
        snapshot={createSnapshot()}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={onActivateRoom}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getAllByRole("button", { name: "查看回退详情" })[0]);

    expect(await screen.findByText("回退详情")).toBeTruthy();
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getAllByText("章节频道 -> 细纲频道").length).toBeGreaterThan(0);
    expect(within(dialog).getAllByText("第二阶段还没补齐关键伏笔，当前章节推进会断层。").length).toBeGreaterThan(0);
    expect(within(dialog).getByText("把世界观伏笔和角色动机先补完整，再回到章节推进。")).toBeTruthy();
    expect(within(dialog).getByText("补齐下游发现的问题")).toBeTruthy();
    expect(within(dialog).getByText("回补上游伏笔")).toBeTruthy();

    await user.click(within(dialog).getByRole("button", { name: "跳到修补频道" }));

    await waitFor(() => {
      expect(onActivateRoom).toHaveBeenCalledWith("stage2_outline");
    });
  });

  it("shows resolved rollback history even when there are no open rollback requests", async () => {
    const user = userEvent.setup();
    const resolvedRequest = createRollbackRequest({
      rollback_id: "rollback-resolved",
      status: "resolved",
      severity: "soft",
      resolution_note: "上游已经补齐伏笔铺垫，下游可以恢复推进。",
      resolved_at: "2026-04-01T11:00:00Z",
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

    expect(screen.getByText("当前没有打开的回退请求，最近有已解决记录。")).toBeTruthy();
    expect(screen.getByText("上游已经补齐伏笔铺垫，下游可以恢复推进。")).toBeTruthy();

    await user.click(screen.getByText("章节频道 -> 细纲频道"));

    expect(await screen.findByText("处理结果说明")).toBeTruthy();
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("处理结果说明")).toBeTruthy();
    expect(within(dialog).getByText("上游已经补齐伏笔铺垫，下游可以恢复推进。")).toBeTruthy();
    expect(within(dialog).getByText("已解决")).toBeTruthy();
  });
});
