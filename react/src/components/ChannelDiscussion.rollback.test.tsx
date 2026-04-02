// @vitest-environment jsdom

import "@/test/setup";

import { listExperiencePacks, updateAgentExperiencePacks } from "@/lib/api";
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
  reorderAcceptanceItems: vi.fn(),
  reorderRooms: vi.fn(),
  reopenAcceptanceItem: vi.fn(),
  restoreAcceptanceItem: vi.fn(),
  streamChat: vi.fn(),
  updateAgentExperiencePacks: vi.fn(),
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

function createRoom(stage: string, title: string, chainId: string, ownerLabel = "导演"): Room {
  return {
    room_id: `room-${stage}`,
    project_id: "project-1",
    stage,
    title,
    description: `${title}说明`,
    owner_agent_id: "agent-owner",
    owner_agent_name: "director_agent",
    owner_agent_label: ownerLabel,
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

function createAgentMember(
  overrides: Partial<ProjectSnapshot["room_members"][number]> = {}
): ProjectSnapshot["room_members"][number] {
  return {
    agent_id: overrides.agent_id ?? "agent-owner",
    project_id: "project-1",
    name: overrides.name ?? "director_agent",
    label: overrides.label ?? "导演",
    description: overrides.description ?? "当前频道 owner",
    kind: overrides.kind ?? "owner",
    source: overrides.source ?? "system",
    status: overrides.status ?? "active",
    system_prompt: overrides.system_prompt ?? null,
    effective_system_prompt: overrides.effective_system_prompt ?? null,
    prompt_patch: overrides.prompt_patch ?? null,
    prompt_patch_source: overrides.prompt_patch_source ?? null,
    prompt_patch_updated_at: overrides.prompt_patch_updated_at ?? null,
    experience_packs: overrides.experience_packs ?? null,
    experience_pack_source: overrides.experience_pack_source ?? null,
    experience_pack_updated_at: overrides.experience_pack_updated_at ?? null,
    optimizer_report: overrides.optimizer_report ?? null,
    optimizer_report_source: overrides.optimizer_report_source ?? null,
    optimizer_report_updated_at: overrides.optimizer_report_updated_at ?? null,
    governance_signals: overrides.governance_signals ?? null,
    governance_signals_updated_at: overrides.governance_signals_updated_at ?? null,
    permissions: overrides.permissions ?? null,
    metadata: overrides.metadata ?? {},
    created_at: overrides.created_at ?? "2026-04-01T08:00:00Z",
    updated_at: overrides.updated_at ?? "2026-04-01T08:00:00Z",
  };
}

function createSnapshot(options?: {
  currentRoomStage?: string;
  rollbackRequests?: RollbackRequest[];
  rollbackSummary?: RollbackSummary;
  roomMembers?: ProjectSnapshot["room_members"];
  canonEntries?: ProjectSnapshot["canon_entries"];
  artifacts?: ProjectSnapshot["artifacts"];
  ownerLabel?: string;
}): ProjectSnapshot {
  const ownerLabel = options?.ownerLabel ?? "导演";
  const rooms = [
    createRoom("stage2_outline", "细纲频道", "chain-stage2", ownerLabel),
    createRoom("stage3_director", "章节频道", "chain-stage3", ownerLabel),
  ];
  const currentRoomStage = options?.currentRoomStage ?? "stage3_director";
  const rollbackRequests = options?.rollbackRequests ?? [createRollbackRequest()];
  const roomMembers = options?.roomMembers ?? [createAgentMember({ label: ownerLabel })];
  const canonEntries = options?.canonEntries ?? [];
  const artifacts = options?.artifacts ?? [];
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

describe("ChannelDiscussion rollback interactions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listExperiencePacks).mockResolvedValue([]);
  });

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

  it("shows agent prompt and resource details, and switches resource detail when another card is clicked", async () => {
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
          ownerLabel: "统筹导演",
          roomMembers: [
            createAgentMember({
              label: "统筹导演",
              description: "负责当前频道的协作调度和执行推进。",
              effective_system_prompt: "你是统筹导演，先做协作判断，再安排写作执行。",
              prompt_patch:
                "[Project Prompt Patch]\nApply these project-specific adjustments.\nExtra guidance: Keep staffing decisions visible in the room.",
              prompt_patch_source: "agent_optimizer_agent",
              prompt_patch_updated_at: "2026-04-01T10:40:00Z",
              experience_pack_source: "manual_curator",
              experience_pack_updated_at: "2026-04-01T10:41:00Z",
              experience_packs: [
                {
                  name: "owner_collaboration_first",
                  title: "Collaboration First",
                  description: "Check existing collaborators before answering alone on multi-domain work.",
                  content:
                    "# Collaboration First\n\nWhen a task crosses multiple domains, check existing collaborators before answering alone.",
                  source: "active",
                },
              ],
              optimizer_report_source: "agent_optimizer_layer",
              optimizer_report_updated_at: "2026-04-01T10:42:00Z",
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
                      summary: "在多领域任务前先检查现有协作者，并说明是否需要补位。",
                      rationale: "协作问题已经重复出现。",
                      repeat_count: 2,
                    },
                  ],
                  code: [
                    {
                      target: "code",
                      priority: "high",
                      family: "collaboration",
                      family_label: "协作触发与补位判断",
                      summary: "补充 silent collaboration skip 检测。",
                      rationale: "当前仅能看到显式协作动作。",
                      repeat_count: 2,
                    },
                  ],
                  human: [
                    {
                      target: "human",
                      priority: "medium",
                      family: "knowledge",
                      family_label: "知识、经验与方法论缺口",
                      summary: "人工补充该类任务的 few-shot 案例。",
                      rationale: "需要额外方法论支架。",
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
                    recommendation_summaries: ["在多领域任务前先检查现有协作者，并说明是否需要补位。"],
                    applied_at: "2026-04-01T10:42:00Z",
                  },
                  {
                    layer: "code",
                    mode: "review_required",
                    status: "review_required",
                    summary: "Repeated low-score findings suggest a runtime or product-code follow-up.",
                    reason: "Some gaps are better fixed through runtime checks, tooling, or workflow changes than prompt edits.",
                    source_family_labels: ["协作触发与补位判断"],
                    recommendation_summaries: ["补充 silent collaboration skip 检测。"],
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
                        created_at: "2026-04-01T09:30:00Z",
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
              governance_signals_updated_at: "2026-04-01T10:41:00Z",
              permissions: {
                tool_permissions: ["review_story_state", "ensure_specialist_agent"],
                delegation_permissions: ["chapter_writer_agent"],
                readable_resources: [
                  {
                    key: "canon_entries",
                    label: "设定资料",
                    description: "查看当前已确认的世界设定。",
                    scope: "project",
                    resource_kind: "canon",
                    supports_detail: true,
                    detail_key: "canon_entries",
                  },
                  {
                    key: "artifacts",
                    label: "项目产物",
                    description: "查看大纲、计划和草稿产物。",
                    scope: "project",
                    resource_kind: "artifact",
                    supports_detail: true,
                    detail_key: "artifacts",
                  },
                ],
                writable_resources: [],
                file_access_scope: ["仅可操作项目内结构化资料"],
                permission_note: "可以点击卡片查看当前项目内的最新资料。",
              },
            }),
          ],
          canonEntries: [
            {
              canon_id: "canon-1",
              project_id: "project-1",
              category: "世界观",
              title: "帝国铁律",
              content: "帝国只能由皇室开启，任何地方军队不得私自进入。",
              status: "approved",
              source_chain_id: null,
              source_packet_id: null,
              version: 1,
              created_at: "2026-04-01T08:00:00Z",
              updated_at: "2026-04-01T08:30:00Z",
            },
          ],
          artifacts: [
            {
              artifact_id: "artifact-1",
              project_id: "project-1",
              kind: "outline",
              title: "第一章大纲",
              content: "先建立权力格局，再把冲突点落到现场调度里。",
              version: 1,
              source_chain_id: null,
              source_packet_id: null,
              created_by: "director_agent",
              chapter_number: null,
              volume_number: null,
              room_stage: "stage3_director",
              metadata: {},
              created_at: "2026-04-01T09:00:00Z",
            },
          ],
        })}
        autoRunJob={null}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("tab", { name: "Agent" }));

    const ownerName = screen
      .getAllByText("统筹导演")
      .find((element) => element.closest("div")?.parentElement?.parentElement?.querySelector("button"));
    expect(ownerName).toBeTruthy();

    const ownerButton = ownerName?.closest("div")?.parentElement?.parentElement?.querySelector("button");
    expect(ownerButton).toBeTruthy();

    await user.click(ownerButton as HTMLElement);

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Agent 详情")).toBeTruthy();
    expect(within(dialog).getByText("你是统筹导演，先做协作判断，再安排写作执行。")).toBeTruthy();
    expect(within(dialog).getByText("项目优化补丁")).toBeTruthy();
    expect(within(dialog).getByText(/Keep staffing decisions visible in the room/)).toBeTruthy();
    expect(within(dialog).getByText("经验包 / 方法论")).toBeTruthy();
    expect(within(dialog).getByText("Collaboration First")).toBeTruthy();
    expect(within(dialog).getByText("独立优化层报告")).toBeTruthy();
    expect(within(dialog).getByText("agent_optimizer_layer")).toBeTruthy();
    expect(within(dialog).getByText("建议改动层级")).toBeTruthy();
    expect(within(dialog).getByText("项目 Patch")).toBeTruthy();
    expect(within(dialog).getByText("已执行")).toBeTruthy();
    expect(within(dialog).getByText("代码改造")).toBeTruthy();
    expect(within(dialog).getByText("建议推代码优化")).toBeTruthy();
    expect(within(dialog).getAllByText(/silent collaboration skip/).length).toBeGreaterThan(0);
    expect(within(dialog).getByText("重复低分问题族")).toBeTruthy();
    expect(within(dialog).getByText("协作治理信号")).toBeTruthy();
    expect(within(dialog).getByText("补专用协作者 2")).toBeTruthy();
    expect(within(dialog).getByText("邀请进频道 1")).toBeTruthy();
    expect(within(dialog).getByText("review 未通过 1")).toBeTruthy();
    expect(within(dialog).getByText("收到 rollback 2")).toBeTruthy();
    expect(within(dialog).getByText("可访问资料")).toBeTruthy();
    expect(within(dialog).getByText("资料详情")).toBeTruthy();

    expect(await within(dialog).findByText("帝国铁律")).toBeTruthy();
    expect(within(dialog).getByText("已确认 1")).toBeTruthy();

    await user.click(within(dialog).getByRole("button", { name: /项目产物/ }));

    await waitFor(() => {
      expect(within(dialog).getByText("第一章大纲")).toBeTruthy();
    });
    expect(within(dialog).getByText("产物总数 1")).toBeTruthy();
    expect(within(dialog).queryByText("帝国铁律")).toBeNull();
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
          experience_pack_updated_at: "2026-04-01T11:00:00Z",
          experience_packs: [
            {
              name: "acceptance_evidence_gate",
              title: "Acceptance Evidence Gate",
              description: "Require concrete acceptance evidence before calling work done.",
              content:
                "# Acceptance Evidence Gate\n\nBefore completion, cite the concrete artifact, review signal, or checklist result that proves the work passed.",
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
        description: "Require concrete acceptance evidence before calling work done.",
        content:
          "# Acceptance Evidence Gate\n\nBefore completion, cite the concrete artifact, review signal, or checklist result that proves the work passed.",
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

    await user.click(screen.getByRole("tab", { name: "Agent" }));

    const ownerSection = screen
      .getAllByText("频道主")
      .at(-1)
      ?.closest("div")
      ?.parentElement?.parentElement;
    expect(ownerSection).toBeTruthy();

    const ownerButton = ownerSection?.querySelector("button");
    expect(ownerButton).toBeTruthy();

    await user.click(ownerButton as HTMLElement);

    const dialog = await screen.findByRole("dialog");
    const packButton = await within(dialog).findByRole("button", { name: /Acceptance Evidence Gate/i });
    await user.click(packButton);
    await user.click(within(dialog).getByRole("button", { name: "保存到 Agent" }));

    await waitFor(() => {
      expect(updateAgentExperiencePacks).toHaveBeenCalledWith("project-1", "agent-owner", {
        packNames: ["acceptance_evidence_gate"],
        replace: true,
        source: "manual_curator",
      });
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(updatedSnapshot);
  });
});
