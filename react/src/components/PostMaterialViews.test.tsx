// @vitest-environment jsdom

import "@/test/setup";

import {
  closeChannelPost,
  createChannelPost,
  createChannelPostObjection,
  fetchProjectSnapshot,
  publishChannelPost,
  requestChannelPostReview,
  resolveMaterialImpact,
  streamRegenerateChatReply,
  streamChat,
  truncateChatHistory,
} from "@/lib/api";
import type { AgentProfile, ChannelPost, MaterialImpactLink, ProjectSnapshot, PublicMaterial, Room } from "@/lib/types";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import ChannelPostWorkspace from "./ChannelPostWorkspace";
import PublicMaterialsView from "./PublicMaterialsView";

vi.mock("@/lib/api", () => ({
  closeChannelPost: vi.fn(),
  createChannelPost: vi.fn(),
  createChannelPostObjection: vi.fn(),
  fetchProjectSnapshot: vi.fn(),
  publishChannelPost: vi.fn(),
  requestChannelPostReview: vi.fn(),
  resolveMaterialImpact: vi.fn(),
  streamRegenerateChatReply: vi.fn(),
  streamChat: vi.fn(),
  truncateChatHistory: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

function createRoom(stage: string, title: string): Room {
  return {
    room_id: `room-${stage}`,
    project_id: "project-1",
    stage,
    title,
    description: `${title} description`,
    owner_agent_id: "agent-owner",
    owner_agent_name: "world_spirit_agent",
    owner_agent_label: "世界主理",
    chain_id: `chain-${stage}`,
    chain_aliases: [`chain-${stage}`],
    latest_activity_at: "2026-04-02T10:00:00Z",
    latest_activity_preview: `${title} latest activity`,
    status: "active",
    sort_order: stage === "stage1_world" ? 0 : 10,
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
  };
}

function createAgentProfileFixture(
  agentId: string,
  label: string,
  overrides: Partial<AgentProfile> = {}
): AgentProfile {
  return {
    agent_id: agentId,
    project_id: "project-1",
    name: `${agentId}_name`,
    label,
    description: `${label}负责推动当前房间协作继续前进。`,
    kind: "specialist",
    source: "project",
    status: "active",
    system_prompt: `${label}的系统提示词`,
    effective_system_prompt: `${label}的当前生效提示词`,
    permissions: {
      tool_permissions: ["query_history"],
      delegation_permissions: ["delegate_specialist"],
      readable_resources: [
        {
          key: `${agentId}-canon`,
          label: `${label}设定资料`,
          description: `${label}可以读取当前项目的设定资料。`,
          scope: "room",
          resource_kind: "canon",
          supports_detail: true,
          detail_key: `${agentId}-canon`,
        },
      ],
      writable_resources: [
        {
          key: `${agentId}-artifact`,
          label: `${label}笔记`,
          description: `${label}可以写入当前房间的工作笔记。`,
          scope: "room",
          resource_kind: "artifact",
          supports_detail: true,
          detail_key: `${agentId}-artifact`,
        },
      ],
      file_access_scope: [],
      permission_note: `${label}的权限备注`,
    },
    metadata: {},
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
    ...overrides,
  };
}

function createChannelPostFixture(
  postId: string,
  title: string,
  domain: ChannelPost["domain"],
  status: ChannelPost["status"],
  overrides: Partial<ChannelPost> = {}
): ChannelPost {
  return {
    post_id: postId,
    project_id: "project-1",
    room_id: "room-stage1_world",
    room_stage: "stage1_world",
    domain,
    title,
    proposer_name: "user",
    motivation: `${title} motivation`,
    impact_scope: "stage1_world",
    alternatives: "Keep the previous version.",
    risks: "Downstream work may diverge.",
    existing_coverage: "Not yet landed.",
    status,
    acceptance_item_id: null,
    published_material_id: null,
    parent_post_id: null,
    relation_type: "post",
    source_material_id: null,
    current_chain_id: `chain-${postId}`,
    previous_chain_id: null,
    metadata: {},
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
    chain_id: `chain-${postId}`,
    chain_aliases: [`chain-${postId}`],
    latest_activity_at: "2026-04-02T10:00:00Z",
    latest_activity_preview: `${title} latest activity`,
    ...overrides,
  };
}

function createImpactFixture(
  impactId: string,
  overrides: Partial<MaterialImpactLink> = {}
): MaterialImpactLink {
  return {
    impact_id: impactId,
    project_id: "project-1",
    material_id: "material-disputed",
    revision_id: "revision-disputed",
    target_type: "channel_post",
    target_id: "post-character",
    impact_action: "review_needed",
    status: "open",
    note: "Review the dependent post after updating this material.",
    metadata: {},
    created_at: "2026-04-02T09:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
    resolved_at: null,
    ...overrides,
  };
}

function createMaterialFixture(
  materialId: string,
  title: string,
  status: PublicMaterial["status"],
  overrides: Partial<PublicMaterial> = {}
): PublicMaterial {
  return {
    material_id: materialId,
    project_id: "project-1",
    source_post_id: overrides.source_post_id ?? "post-world",
    room_stage: overrides.room_stage ?? "stage1_world",
    domain: overrides.domain ?? "world_rule",
    title,
    status,
    active_revision_id: overrides.active_revision_id ?? `revision-${materialId}`,
    current_version: overrides.current_version ?? 1,
    review_acceptance_item_id: null,
    review_result_id: null,
    metadata: {},
    created_at: "2026-04-02T08:00:00Z",
    updated_at: "2026-04-02T10:00:00Z",
    revisions: overrides.revisions ?? [
      {
        revision_id: overrides.active_revision_id ?? `revision-${materialId}`,
        material_id: materialId,
        project_id: "project-1",
        source_post_id: overrides.source_post_id ?? "post-world",
        version: overrides.current_version ?? 1,
        title,
        content: `${title} content`,
        status: status === "disputed" ? "disputed" : "active",
        review_acceptance_item_id: null,
        review_result_id: null,
        metadata: {},
        created_at: "2026-04-02T08:00:00Z",
        updated_at: "2026-04-02T10:00:00Z",
      },
    ],
    active_revision: overrides.active_revision ?? {
      revision_id: overrides.active_revision_id ?? `revision-${materialId}`,
      material_id: materialId,
      project_id: "project-1",
      source_post_id: overrides.source_post_id ?? "post-world",
      version: overrides.current_version ?? 1,
      title,
      content: `${title} content`,
      status: status === "disputed" ? "disputed" : "active",
      review_acceptance_item_id: null,
      review_result_id: null,
      metadata: {},
      created_at: "2026-04-02T08:00:00Z",
      updated_at: "2026-04-02T10:00:00Z",
    },
    impacts: overrides.impacts ?? [],
    impact_count: overrides.impact_count ?? 0,
    open_impact_count: overrides.open_impact_count ?? 0,
    ...overrides,
  };
}

function createSnapshot(overrides: Partial<ProjectSnapshot> = {}): ProjectSnapshot {
  const stage1Room = createRoom("stage1_world", "World Room");
  const stage2Room = createRoom("stage2_outline", "Outline Room");
  const worldPost = createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing");

  return {
    project: {
      project_id: "project-1",
      title: "Test Project",
      genre: "Fantasy",
      premise: "Used for component regression tests.",
      status: "active",
      created_at: "2026-04-02T08:00:00Z",
      updated_at: "2026-04-02T10:00:00Z",
    },
    chain_id: worldPost.current_chain_id,
    current_post: worldPost,
    provider: "test",
    model: "test-model",
    provider_source: "test",
    conversation: [],
    summary: {
      project: null,
      canon: { approved: 0, proposed: 0, total: 0 },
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
      stage: "stage1_world",
      approved_canon: 0,
      proposed_canon: 0,
      artifacts: [],
      recommended_action: "Continue the current discussion.",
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
      can_confirm: false,
      can_generate_outline: false,
      can_generate_chapter: false,
    },
    room_workflows: {},
    acceptance_items_by_room: { stage1_world: [], stage2_outline: [] },
    acceptance_summary_by_room: {},
    project_acceptance_summary: {
      total_rooms: 2,
      completed_rooms: 0,
      all_rooms_completed: false,
      pending_room_stages: ["stage1_world", "stage2_outline"],
      current_room_stage: "stage1_world",
      current_item_id: null,
      room_order: ["stage1_world", "stage2_outline"],
    },
    rollback_requests: [],
    rollback_summary: {
      total: 0,
      open_total: 0,
      open_hard: 0,
      open_soft: 0,
      blocking_room_stages: [],
      blocking_target_room_stage: null,
    },
    channel_posts_by_room: { stage1_world: [worldPost], stage2_outline: [] },
    public_materials: [],
    material_impacts: [],
    activity: [],
    stream_preview: [],
    current_room: stage1Room,
    rooms: [stage1Room, stage2Room],
    room_members: [],
    invitable_agents: [],
    available_agents: [],
    canon_entries: [],
    artifacts: [],
    chapters: [],
    characters: [],
    foreshadows: [],
    trace: "",
    ...overrides,
  } as ProjectSnapshot;
}

describe("ChannelPostWorkspace", () => {
  it("filters posts by domain and status, then selects the filtered post", async () => {
    const user = userEvent.setup();
    const onSelectPost = vi.fn();

    const characterPost = createChannelPostFixture("post-character", "Published Character Post", "character", "published");
    const reviewPost = createChannelPostFixture("post-main", "Main Plot Review", "main_plot", "review_pending");

    const snapshot = createSnapshot({
      channel_posts_by_room: {
        stage1_world: [
          createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing"),
          characterPost,
          reviewPost,
        ],
        stage2_outline: [],
      },
      current_post: createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing"),
    });

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={snapshot}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={onSelectPost}
        isRoomSwitching={false}
      />
    );

    const selects = screen.getAllByRole("combobox");
    await user.selectOptions(selects[0], "character");
    await user.selectOptions(selects[1], "published");

    expect(screen.getByRole("button", { name: /Published Character Post/i })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /World Rule Draft/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /Main Plot Review/i })).toBeNull();

    await user.click(screen.getByRole("button", { name: /Published Character Post/i }));

    expect(onSelectPost).toHaveBeenCalledWith("post-character");
  });

  it("rewinds the current post chain from a selected message", async () => {
    const user = userEvent.setup();
    const currentPost = createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing");
    const nextSnapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [
        {
          role: "user",
          content: "First kept message",
          label: "用户",
          sender: "user",
          packet_id: "packet-keep",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
      ],
    });
    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: currentPost.current_chain_id,
      post_id: currentPost.post_id,
      packet_id: "packet-keep",
      deleted_packet_count: 2,
      snapshot: nextSnapshot,
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    const snapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [
        {
          role: "user",
          content: "First kept message",
          label: "用户",
          sender: "user",
          packet_id: "packet-keep",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant",
          content: "Second message should be removed",
          label: "世界主理",
          sender: "world_spirit_agent",
          packet_id: "packet-remove",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    });
    const onSnapshotChange = vi.fn();

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={snapshot}
        onSnapshotChange={onSnapshotChange}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={vi.fn()}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getAllByRole("button", { name: /回退到这里/i })[0]);
    await user.click(screen.getByRole("button", { name: "确认回退" }));

    await waitFor(() => {
      expect(truncateChatHistory).toHaveBeenCalledWith("project-1", {
        packet_id: "packet-keep",
        chain_id: currentPost.current_chain_id,
        room_stage: "stage1_world",
        post_id: currentPost.post_id,
      });
    });
    expect(fetchProjectSnapshot).toHaveBeenCalledWith("project-1", "stage1_world", currentPost.post_id);
    expect(onSnapshotChange).toHaveBeenCalledWith(nextSnapshot);
  });

  it("can rewind a post discussion including the selected message itself", async () => {
    const user = userEvent.setup();
    const currentPost = createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing");
    const nextSnapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [],
    });
    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: currentPost.current_chain_id,
      post_id: currentPost.post_id,
      packet_id: "packet-keep",
      deleted_packet_count: 2,
      snapshot: nextSnapshot,
    });
    vi.mocked(fetchProjectSnapshot).mockResolvedValue(nextSnapshot);

    const snapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [
        {
          role: "assistant",
          content: "Delete me too",
          label: "世界主理",
          sender: "world_spirit_agent",
          packet_id: "packet-keep",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant",
          content: "Remove the later reply as well",
          label: "世界主理",
          sender: "world_spirit_agent",
          packet_id: "packet-remove",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    });

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={snapshot}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={vi.fn()}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getAllByRole("button", { name: /回退到这里/i })[0]);
    await user.click(screen.getByRole("checkbox", { name: /连这条消息一起删除/i }));
    await user.click(screen.getByRole("button", { name: "确认回退" }));

    await waitFor(() => {
      expect(truncateChatHistory).toHaveBeenCalledWith("project-1", {
        packet_id: "packet-keep",
        chain_id: currentPost.current_chain_id,
        room_stage: "stage1_world",
        post_id: currentPost.post_id,
        inclusive: true,
      });
    });
  });

  it("can regenerate a post reply", async () => {
    const user = userEvent.setup();
    const currentPost = createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing");
    const nextSnapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [
        {
          role: "user",
          content: "Please answer again.",
          label: "用户",
          sender: "user",
          packet_id: "packet-user",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant",
          content: "A regenerated reply",
          label: "世界主理",
          sender: "world_spirit_agent",
          packet_id: "packet-new-reply",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    });
    vi.mocked(truncateChatHistory).mockResolvedValue({
      project_id: "project-1",
      chain_id: currentPost.current_chain_id,
      post_id: currentPost.post_id,
      packet_id: "packet-user",
      deleted_packet_count: 1,
      snapshot: createSnapshot({
        current_post: currentPost,
        chain_id: currentPost.current_chain_id,
        conversation: [
          {
            role: "user",
            content: "Please answer again.",
            label: "鐢ㄦ埛",
            sender: "user",
            packet_id: "packet-user",
            chain_id: currentPost.current_chain_id,
            acceptance_item_id: null,
            timestamp: "2026-04-02T10:00:00Z",
          },
        ],
      }),
    } as never);
    vi.mocked(streamRegenerateChatReply).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onComplete?.({
        project_id: "project-1",
        chain_id: currentPost.current_chain_id,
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

    const snapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [
        {
          role: "user",
          content: "Please answer again.",
          label: "用户",
          sender: "user",
          packet_id: "packet-user",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
        {
          role: "assistant",
          content: "Original reply",
          label: "世界主理",
          sender: "world_spirit_agent",
          packet_id: "packet-reply",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:01:00Z",
        },
      ],
    });

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={snapshot}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={vi.fn()}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: "从这里重新回答" }));
    await user.click(screen.getByRole("button", { name: "确认重新回答" }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "纭閲嶆柊鍥炵瓟" })).toBeNull();
      expect(truncateChatHistory).toHaveBeenCalledWith("project-1", {
        packet_id: "packet-user",
        chain_id: currentPost.current_chain_id,
        room_stage: "stage1_world",
        post_id: currentPost.post_id,
      });
      expect(streamRegenerateChatReply).toHaveBeenCalledWith(
        "project-1",
        {
          packet_id: "packet-user",
          chain_id: currentPost.current_chain_id,
          room_stage: "stage1_world",
          post_id: currentPost.post_id,
        },
        expect.any(Object)
      );
    });
  });

  it("quotes a message into the composer", async () => {
    const user = userEvent.setup();
    const currentPost = createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing");
    const snapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [
        {
          role: "assistant",
          content: "请基于这条消息继续细化人物冲突。",
          label: "世界主理",
          sender: "world_spirit_agent",
          packet_id: "packet-quote",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:00:00Z",
        },
      ],
    });

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={snapshot}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={vi.fn()}
        isRoomSwitching={false}
      />
    );

    await user.click(screen.getByRole("button", { name: "引用这条消息" }));

    const composer = screen.getByPlaceholderText("围绕当前帖子继续讨论...");
    expect((composer as HTMLTextAreaElement).value).toContain("引用消息：世界主理");
    expect((composer as HTMLTextAreaElement).value).toContain("请围绕这条消息继续：");
  });

  it("keeps the post composer empty when the user message was already persisted before a stream error", async () => {
    const user = userEvent.setup();
    const currentPost = createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing");
    const nextSnapshot = createSnapshot({
      current_post: currentPost,
      chain_id: currentPost.current_chain_id,
      conversation: [
        {
          role: "user",
          content: "请继续围绕这个设定推进。",
          label: "用户",
          sender: "user",
          packet_id: "packet-user-sent",
          chain_id: currentPost.current_chain_id,
          acceptance_item_id: null,
          timestamp: "2026-04-02T10:03:00Z",
        },
      ],
    });
    const onSnapshotChange = vi.fn();

    vi.mocked(streamChat).mockImplementation(async (_projectId, _input, handlers) => {
      handlers.onError?.({
        project_id: "project-1",
        chain_id: currentPost.current_chain_id,
        post_id: currentPost.post_id,
        reply: "",
        error: "帖子链后处理失败",
        snapshot: nextSnapshot,
      } as never);
    });

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={createSnapshot({
          current_post: currentPost,
          chain_id: currentPost.current_chain_id,
        })}
        onSnapshotChange={onSnapshotChange}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={vi.fn()}
        isRoomSwitching={false}
      />
    );

    const composer = screen.getByPlaceholderText(/围绕当前帖子继续讨论/i) as HTMLTextAreaElement;
    await user.type(composer, "请继续围绕这个设定推进。");
    await user.click(screen.getByRole("button", { name: "发送" }));

    await waitFor(() => {
      expect(onSnapshotChange).toHaveBeenCalledWith(nextSnapshot);
    });
    expect(composer.value).toBe("");
  });

  it("opens room agent details in a dialog", async () => {
    const user = userEvent.setup();
    const ownerAgent = createAgentProfileFixture("agent-owner", "世界主理", {
      kind: "owner",
      name: "world_owner_agent",
    });
    const specialistAgent = createAgentProfileFixture("agent-specialist", "设定顾问", {
      name: "lore_specialist_agent",
      description: "负责跟踪世界细节与连续性约束。",
      effective_system_prompt: "设定顾问的提示词预览",
      permissions: {
        tool_permissions: ["query_history", "query_canon"],
        tool_details: [
          {
            name: "query_history",
            description: "Read room or project history.",
            parameters: {
              type: "object",
              properties: {
                query: {
                  type: "string",
                  description: "Optional text query.",
                },
              },
              required: [],
            },
          },
          {
            name: "query_canon",
            description: "Query canon entries for the current novel project.",
            parameters: {
              type: "object",
              properties: {
                status: {
                  type: "string",
                  description: "Optional status filter.",
                  enum: ["proposed", "approved"],
                },
                category: {
                  type: "string",
                  description: "Optional category filter.",
                  enum: ["world", "rule", "character"],
                },
                limit: {
                  type: "integer",
                  description: "Maximum number of canon entries to return.",
                },
              },
              required: [],
            },
          },
        ],
        delegation_permissions: ["delegate_specialist", "review_project_agent"],
        readable_resources: [
          {
            key: "lore-canon",
            label: "世界设定资料",
            description: "读取当前房间相关的设定条目。",
            scope: "room",
            resource_kind: "canon",
            supports_detail: true,
            detail_key: "lore-canon",
          },
        ],
        writable_resources: [
          {
            key: "lore-notes",
            label: "设定工作笔记",
            description: "写入房间级别的设定参考笔记。",
            scope: "room",
            resource_kind: "artifact",
            supports_detail: true,
            detail_key: "lore-notes",
          },
        ],
        file_access_scope: [],
      },
    });

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={createSnapshot({
          room_members: [ownerAgent, specialistAgent],
        })}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={vi.fn()}
        isRoomSwitching={false}
      />
    );

    expect(screen.getByText("参与角色")).toBeTruthy();
    expect(screen.getByRole("button", { name: /世界主理/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: /设定顾问/i })).toBeTruthy();
    expect(screen.queryByText("智能体详情")).toBeNull();

    await user.click(screen.getByRole("button", { name: /设定顾问/i }));

    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(screen.getByText("智能体详情")).toBeTruthy();
    expect(screen.getByText("设定顾问的提示词预览")).toBeTruthy();

    await user.click(screen.getByLabelText("agent-detail-nav-tool-query_canon"));
    expect(screen.getByText("工具详情")).toBeTruthy();
    expect(screen.getByText("查询项目中的设定条目，适合先核对世界观、规则、人物或历史共识。")).toBeTruthy();
    expect(screen.getByText("status")).toBeTruthy();
    expect(screen.getByText("category")).toBeTruthy();
    expect(screen.getByText("limit")).toBeTruthy();
    expect(screen.getAllByText("可选").length).toBeGreaterThan(0);
    expect(screen.getByText("approved / 已确认")).toBeTruthy();
    expect(screen.getByText("world / 世界")).toBeTruthy();

    await user.click(screen.getByLabelText("agent-detail-nav-readable-lore-canon"));
    expect(screen.getByText("可读资料详情")).toBeTruthy();
    expect(screen.getAllByText("世界设定资料").length).toBeGreaterThan(0);
    expect(screen.getByText("读取当前房间相关的设定条目。")).toBeTruthy();
  });
  it("keeps the post view separate from the channel main chain", async () => {
    const onSelectPost = vi.fn();

    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={createSnapshot({
          current_post: null,
          channel_posts_by_room: {
            stage1_world: [
              createChannelPostFixture("post-world", "World Rule Draft", "world_rule", "discussing"),
              createChannelPostFixture("post-character", "Character Hook", "character", "published"),
            ],
            stage2_outline: [],
          },
        })}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={onSelectPost}
        isRoomSwitching={false}
      />
    );

    await waitFor(() => {
      expect(onSelectPost).toHaveBeenCalledWith("post-world");
    });
    expect(screen.queryByText("频道主链")).toBeNull();
    expect(screen.getByText("帖子流说明")).toBeTruthy();
    expect(screen.getByText("最近帖子")).toBeTruthy();
  });
  it("shows an empty-state title instead of a perpetual switching title when the room has no posts", () => {
    render(
      <ChannelPostWorkspace
        projectId="project-1"
        snapshot={createSnapshot({
          current_post: null,
          channel_posts_by_room: {
            stage1_world: [],
            stage2_outline: [],
          },
        })}
        onSnapshotChange={vi.fn()}
        onActivateRoom={vi.fn().mockResolvedValue(undefined)}
        onSelectPost={vi.fn()}
        isRoomSwitching={false}
      />
    );

    expect(screen.getByText("当前频道暂无帖子")).toBeTruthy();
    expect(screen.queryByText("正在切换帖子...")).toBeNull();
  });
});

describe("PublicMaterialsView", () => {
  it("filters materials by status, opens the source post, and resolves an impact", async () => {
    const user = userEvent.setup();
    const onOpenPost = vi.fn();
    const onSnapshotChange = vi.fn();
    const impact = createImpactFixture("impact-1");

    const disputedMaterial = createMaterialFixture("material-disputed", "Disputed Rule", "disputed", {
      source_post_id: "post-character",
      domain: "character",
      impacts: [impact],
      impact_count: 1,
      open_impact_count: 1,
    });
    const updatedSnapshot = createSnapshot({
      public_materials: [
        createMaterialFixture("material-active", "Active Rule", "active"),
        {
          ...disputedMaterial,
          impacts: [{ ...impact, status: "resolved", resolved_at: "2026-04-02T11:00:00Z" }],
          impact_count: 1,
          open_impact_count: 0,
        },
      ],
    });

    vi.mocked(resolveMaterialImpact).mockResolvedValue(updatedSnapshot);

    render(
      <PublicMaterialsView
        projectId="project-1"
        snapshot={createSnapshot({
          public_materials: [
            createMaterialFixture("material-active", "Active Rule", "active"),
            disputedMaterial,
          ],
          material_impacts: [impact],
        })}
        onSnapshotChange={onSnapshotChange}
        onOpenPost={onOpenPost}
      />
    );

    await user.selectOptions(screen.getByRole("combobox"), "disputed");

    expect(screen.getByRole("button", { name: /Disputed Rule/i })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Active Rule/i })).toBeNull();

    await user.click(screen.getByLabelText("open-source-post-material-disputed"));
    expect(onOpenPost).toHaveBeenCalledWith("stage1_world", "post-character");

    await user.type(screen.getByRole("textbox"), "Handled in the follow-up review.");
    await user.click(screen.getByLabelText("resolve-impact-impact-1"));

    await waitFor(() => {
      expect(resolveMaterialImpact).toHaveBeenCalledWith(
        "project-1",
        "material-disputed",
        "impact-1",
        "Handled in the follow-up review."
      );
    });
    expect(onSnapshotChange).toHaveBeenCalledWith(updatedSnapshot);
  });
});
