// @vitest-environment jsdom

import "@/test/setup";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BrowserRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  activateRoom,
  createAutoRunJob,
  fetchHealth,
  fetchProjectSnapshot,
  getAutoRunJob,
  pauseAutoRunJob,
  reloadRuntime,
} from "@/lib/api";
import type { AutoRunJobResponse, ChapterRecord, ChannelPost, ProjectSnapshot, Room } from "@/lib/types";

import WorkDetail from "./WorkDetail";

vi.mock("@/lib/api", () => ({
  activateRoom: vi.fn(),
  createAutoRunJob: vi.fn(),
  fetchHealth: vi.fn(),
  fetchProjectSnapshot: vi.fn(),
  getAutoRunJob: vi.fn(),
  pauseAutoRunJob: vi.fn(),
  reloadRuntime: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
  },
}));

vi.mock("@/components/ChannelDiscussion", () => ({
  default: ({
    snapshot,
    onActivateRoom,
  }: {
    snapshot: ProjectSnapshot;
    onActivateRoom: (stage: string) => Promise<void>;
  }) => (
    <div data-testid="channels-view">
      <div>{snapshot.current_room?.stage}</div>
      <button onClick={() => void onActivateRoom("stage2_outline")} type="button">
        switch-room-stage2
      </button>
    </div>
  ),
}));

vi.mock("@/components/ChannelPostWorkspace", () => ({
  default: ({
    snapshot,
    onSelectPost,
  }: {
    snapshot: ProjectSnapshot;
    onSelectPost: (postId: string | null) => void;
  }) => (
    <div data-testid="posts-view">
      <div>{snapshot.current_room?.stage}</div>
      <div>{snapshot.current_post?.post_id ?? "no-post"}</div>
      <button onClick={() => onSelectPost("post-rules")} type="button">
        select-post-rules
      </button>
    </div>
  ),
}));

vi.mock("@/components/PublicMaterialsView", () => ({
  default: ({
    onOpenPost,
  }: {
    onOpenPost: (roomStage: string, postId: string) => Promise<void>;
  }) => (
    <div data-testid="materials-view">
      <button onClick={() => void onOpenPost("stage2_outline", "post-outline")} type="button">
        open-outline-post
      </button>
    </div>
  ),
}));

vi.mock("@/components/ContentNetworkView", () => ({
  default: () => <div data-testid="content-view">content network</div>,
}));

vi.mock("@/components/ProjectOverview", () => ({
  default: ({
    onJumpToChapter,
  }: {
    onJumpToChapter: (chapterId: string) => void;
  }) => (
    <div data-testid="overview-view">
      <button onClick={() => onJumpToChapter("chapter-2")} type="button">
        jump-chapter-2
      </button>
    </div>
  ),
}));

vi.mock("@/components/ChapterDetail", () => ({
  default: ({
    activeChapterId,
    onChapterChange,
  }: {
    activeChapterId: string | null;
    onChapterChange: (chapterId: string | null) => void;
  }) => (
    <div data-testid="chapters-view">
      <div>{activeChapterId ?? "no-chapter"}</div>
      <button onClick={() => onChapterChange("chapter-2")} type="button">
        select-chapter-2
      </button>
    </div>
  ),
}));

function createRoom(stage: string, title: string): Room {
  return {
    room_id: `room-${stage}`,
    project_id: "project-1",
    stage,
    title,
    description: `${title} description`,
    owner_agent_id: `owner-${stage}`,
    owner_agent_name: `owner-${stage}`,
    owner_agent_label: `${title} Owner`,
    chain_id: `chain-${stage}`,
    chain_aliases: [],
    latest_activity_at: "2026-04-03T10:00:00Z",
    latest_activity_preview: `${title} preview`,
    status: "active",
    sort_order: stage === "stage1_world" ? 0 : 1,
    created_at: "2026-04-03T08:00:00Z",
    updated_at: "2026-04-03T10:00:00Z",
  };
}

function createPost(postId: string, roomStage: string, title: string): ChannelPost {
  return {
    post_id: postId,
    project_id: "project-1",
    room_id: `room-${roomStage}`,
    room_stage: roomStage,
    domain: roomStage === "stage2_outline" ? "main_plot" : "world_rule",
    title,
    proposer_name: "user",
    motivation: `${title} motivation`,
    impact_scope: roomStage,
    alternatives: "",
    risks: "",
    existing_coverage: "",
    status: "discussing",
    acceptance_item_id: null,
    published_material_id: null,
    parent_post_id: null,
    relation_type: "post",
    source_material_id: null,
    current_chain_id: `chain-${postId}`,
    previous_chain_id: null,
    metadata: {},
    created_at: "2026-04-03T08:00:00Z",
    updated_at: "2026-04-03T10:00:00Z",
    chain_id: `chain-${postId}`,
    chain_aliases: [],
    latest_activity_at: "2026-04-03T10:00:00Z",
    latest_activity_preview: `${title} preview`,
  };
}

function createChapter(chapterId: string, chapterNumber: number, status: string): ChapterRecord {
  return {
    chapter_id: chapterId,
    project_id: "project-1",
    volume_number: 1,
    chapter_number: chapterNumber,
    title: `Chapter ${chapterNumber}`,
    status,
    brief_artifact_id: null,
    draft_artifact_id: null,
    metadata: {},
    created_at: "2026-04-03T08:00:00Z",
    updated_at: "2026-04-03T10:00:00Z",
  };
}

const rooms = [createRoom("stage1_world", "世界频道"), createRoom("stage2_outline", "大纲频道")];
const postsByRoom: Record<string, ChannelPost[]> = {
  stage1_world: [createPost("post-world", "stage1_world", "世界观主贴"), createPost("post-rules", "stage1_world", "规则补充")],
  stage2_outline: [createPost("post-outline", "stage2_outline", "大纲议题")],
};
const chapters = [createChapter("chapter-1", 1, "drafted"), createChapter("chapter-2", 2, "planned")];

function createSnapshot(roomStage = "stage1_world", postId: string | null = null): ProjectSnapshot {
  const currentRoom = rooms.find((room) => room.stage === roomStage) ?? rooms[0];
  const currentPost =
    postId == null
      ? null
      : Object.values(postsByRoom)
          .flat()
          .find((post) => post.post_id === postId) ?? null;

  return {
    project: {
      project_id: "project-1",
      title: "Project One",
      genre: "Fantasy",
      premise: "Premise",
      status: "active",
      created_at: "2026-04-03T08:00:00Z",
      updated_at: "2026-04-03T10:00:00Z",
    },
    chain_id: currentPost?.current_chain_id ?? currentRoom.chain_id,
    current_post: currentPost,
    provider: "openai",
    model: "gpt-test",
    provider_source: "test",
    conversation: [],
    summary: {
      project: null,
      canon: {
        approved: 1,
        proposed: 0,
        total: 1,
      },
      artifacts: [],
      chapters,
      characters: [],
      foreshadows: [],
      agent_health: [],
      consistency: {
        open_foreshadows: 0,
        characters: 0,
        chapters: chapters.length,
        drafted_chapters: 1,
        next_chapter_number: 2,
        warning_count: 0,
        warnings: [],
      },
      rooms: [],
    },
    workflow: {
      stage: "stage2_outline",
      approved_canon: 1,
      proposed_canon: 0,
      artifacts: [],
      recommended_action: "continue",
      next_chapter_number: 2,
      stage_gate: {
        allowed: true,
        rules_passed: true,
        quality_passed: true,
        threshold: 0,
        checks: [],
        missing_items: [],
      },
      chapter_gate: {
        allowed: true,
        required: [],
        missing: [],
        target_chapter_number: 2,
        fallback_used: false,
      },
      room_gate_summary: {
        total: 2,
        completed: 1,
        all_passed: false,
        passed_stages: ["stage1_world"],
        pending_stages: ["stage2_outline"],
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
        completed_rooms: 1,
        all_rooms_completed: false,
        pending_room_stages: ["stage2_outline"],
        current_room_stage: roomStage,
        current_item_id: null,
        room_order: rooms.map((room) => room.stage),
      },
      can_confirm: true,
      can_generate_outline: true,
      can_generate_chapter: false,
    },
    room_workflows: {},
    acceptance_items_by_room: {
      stage1_world: [],
      stage2_outline: [],
    },
    acceptance_summary_by_room: {
      stage1_world: {
        room_stage: "stage1_world",
        room_title: "世界频道",
        total: 0,
        pending: 0,
        discussing: 0,
        review_pending: 0,
        completed: 0,
        archived: 0,
        open_items: 0,
        stage_gate_allowed: true,
        is_completed: false,
      },
      stage2_outline: {
        room_stage: "stage2_outline",
        room_title: "大纲频道",
        total: 0,
        pending: 0,
        discussing: 0,
        review_pending: 0,
        completed: 0,
        archived: 0,
        open_items: 0,
        stage_gate_allowed: true,
        is_completed: false,
      },
    },
    project_acceptance_summary: {
      total_rooms: 2,
      completed_rooms: 1,
      all_rooms_completed: false,
      pending_room_stages: ["stage2_outline"],
      current_room_stage: roomStage,
      current_item_id: null,
      room_order: rooms.map((room) => room.stage),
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
    channel_posts_by_room: postsByRoom,
    public_materials: [],
    material_impacts: [],
    activity: [],
    stream_preview: [],
    current_room: currentRoom,
    rooms,
    room_members: [],
    invitable_agents: [],
    available_agents: [],
    canon_entries: [],
    artifacts: [],
    chapters,
    characters: [],
    foreshadows: [],
    trace: "",
  };
}

function createAutoRunJobResponse(overrides: Partial<AutoRunJobResponse> = {}): AutoRunJobResponse {
  return {
    job_id: "job-1",
    status: "completed",
    project_id: "project-1",
    kind: "auto_run",
    chain_id: "chain-stage1_world",
    error: null,
    created_at: "2026-04-03T10:00:00Z",
    updated_at: "2026-04-03T10:00:00Z",
    payload: {
      max_steps: 6,
      stop_stage: "draft_available",
      timeout: 120,
      pause_requested: false,
      metrics: {
        started_at: "2026-04-03T10:00:00Z",
        ended_at: "2026-04-03T10:00:00Z",
        total_duration_ms: 0,
        steps_total: 0,
        steps_deduped: 0,
        proxy_ms_total: 0,
        send_ms_total: 0,
        snapshot_ms_total: 0,
        last_snapshot_ms: 0,
        error_step_id: null,
        error_category: null,
        last_blocking_reason: null,
        last_blocking_message: null,
        last_snapshot_diagnostics: {},
      },
    },
    steps: [],
    snapshot: createSnapshot(),
    ...overrides,
  };
}

function setUrl(search: string) {
  window.history.replaceState({}, "", `/${search}`);
}

function renderWorkDetail() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <WorkDetail projectId="project-1" onBack={vi.fn()} />
      </BrowserRouter>
    </QueryClientProvider>
  );
}

describe("WorkDetail URL view state", () => {
  beforeEach(() => {
    vi.useRealTimers();
    vi.clearAllMocks();
    window.sessionStorage.clear();
    setUrl("?project=project-1");

    vi.mocked(fetchHealth).mockResolvedValue({
      status: "ok",
      provider: "openai",
      model: "gpt-test",
      provider_source: "test",
      config_valid: true,
      error: null,
      env_path: null,
      env_exists: false,
      data_dir: ".agentworld-data",
    });

    vi.mocked(reloadRuntime).mockResolvedValue({
      status: "ok",
      provider: "openai",
      model: "gpt-test",
      provider_source: "test",
      config_valid: true,
      error: null,
      env_path: null,
      env_exists: false,
      data_dir: ".agentworld-data",
    });

    vi.mocked(createAutoRunJob).mockResolvedValue(
      createAutoRunJobResponse({
        snapshot: createSnapshot(),
      }) as never
    );
    vi.mocked(getAutoRunJob).mockResolvedValue(
      createAutoRunJobResponse({
        snapshot: createSnapshot(),
      }) as never
    );
    vi.mocked(pauseAutoRunJob).mockResolvedValue(
      createAutoRunJobResponse({
        status: "paused",
        payload: {
          max_steps: 6,
          stop_stage: "draft_available",
          timeout: 120,
          pause_requested: true,
          metrics: {
            started_at: "2026-04-03T10:00:00Z",
            ended_at: null,
            total_duration_ms: 0,
            steps_total: 0,
            steps_deduped: 0,
            proxy_ms_total: 0,
            send_ms_total: 0,
            snapshot_ms_total: 0,
            last_snapshot_ms: 0,
            error_step_id: null,
            error_category: null,
            last_blocking_reason: null,
            last_blocking_message: null,
            last_snapshot_diagnostics: {},
          },
        },
        snapshot: createSnapshot(),
      }) as never
    );

    vi.mocked(fetchProjectSnapshot).mockImplementation(async (_projectId, roomStage, postId) => {
      if (postId === "post-world") {
        return createSnapshot("stage1_world", "post-world");
      }
      if (postId === "post-rules") {
        return createSnapshot("stage1_world", "post-rules");
      }
      if (postId === "post-outline") {
        return createSnapshot("stage2_outline", "post-outline");
      }
      if (roomStage === "stage2_outline") {
        return createSnapshot("stage2_outline", null);
      }
      return createSnapshot("stage1_world", null);
    });

    vi.mocked(activateRoom).mockImplementation(async (_projectId, stage) => createSnapshot(stage, null));
  });

  it("opens the requested post directly from URL query", async () => {
    setUrl("?project=project-1&tab=posts&room=stage2_outline&post=post-outline");

    renderWorkDetail();

    expect(await screen.findByTestId("posts-view")).toBeTruthy();
    expect(screen.getByText("post-outline")).toBeTruthy();
    await waitFor(() => {
      expect(fetchProjectSnapshot).toHaveBeenCalledWith("project-1", "stage2_outline", "post-outline");
    });
  });

  it("opens the content view directly from URL query", async () => {
    setUrl("?project=project-1&tab=content");

    renderWorkDetail();

    expect(await screen.findByTestId("content-view")).toBeTruthy();
  });

  it("normalizes invalid room and post query values back into URL", async () => {
    setUrl("?project=project-1&tab=posts&room=missing-room&post=missing-post");

    renderWorkDetail();

    expect(await screen.findByTestId("posts-view")).toBeTruthy();
    await waitFor(() => {
      expect(window.location.search).toContain("tab=posts");
      expect(window.location.search).toContain("room=stage1_world");
      expect(window.location.search).toContain("post=post-world");
    });
  });

  it("migrates legacy sessionStorage state only when URL has no work-detail query", async () => {
    window.sessionStorage.setItem(
      "agentworld:work-detail-view:project-1",
      JSON.stringify({
        activeTab: "posts",
        viewedRoomStage: "stage1_world",
        selectedPostId: "post-rules",
      })
    );

    setUrl("?project=project-1");
    renderWorkDetail();

    expect(await screen.findByTestId("posts-view")).toBeTruthy();
    await waitFor(() => {
      expect(window.location.search).toContain("tab=posts");
      expect(window.location.search).toContain("room=stage1_world");
      expect(window.location.search).toContain("post=post-rules");
    });
  });

  it("syncs room, tab, post, and chapter changes into URL", async () => {
    const user = userEvent.setup();

    renderWorkDetail();

    expect(await screen.findByTestId("channels-view")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "switch-room-stage2" }));
    await waitFor(() => {
      expect(window.location.search).toContain("tab=channels");
      expect(window.location.search).toContain("room=stage2_outline");
    });

    await user.click(screen.getByRole("button", { name: "tab-posts" }));
    expect(await screen.findByTestId("posts-view")).toBeTruthy();
    await waitFor(() => {
      expect(window.location.search).toContain("tab=posts");
      expect(window.location.search).toContain("room=stage2_outline");
      expect(window.location.search).toContain("post=post-outline");
    });

    await user.click(screen.getByRole("button", { name: "tab-chapters" }));
    expect(await screen.findByTestId("chapters-view")).toBeTruthy();
    await waitFor(() => {
      expect(window.location.search).toContain("tab=chapters");
      expect(window.location.search).toContain("chapter=chapter-1");
    });

    await user.click(screen.getByRole("button", { name: "select-chapter-2" }));
    await waitFor(() => {
      expect(window.location.search).toContain("chapter=chapter-2");
    });
  });

  it("shows auto-run blocking diagnostics in the header", async () => {
    vi.mocked(createAutoRunJob).mockResolvedValueOnce(
      createAutoRunJobResponse({
        status: "running",
        payload: {
          max_steps: 6,
          stop_stage: "draft_available",
          timeout: 120,
          pause_requested: false,
          metrics: {
            started_at: "2026-04-03T10:00:00Z",
            ended_at: null,
            total_duration_ms: 0,
            steps_total: 0,
            steps_deduped: 0,
            proxy_ms_total: 0,
            send_ms_total: 0,
            snapshot_ms_total: 0,
            last_snapshot_ms: 0,
            error_step_id: null,
            error_category: null,
            last_blocking_reason: "stage_rules_incomplete",
            last_blocking_message: "当前阶段产出还未满足规则检查，请先补齐缺失项。",
            last_snapshot_diagnostics: { conversation_items: 1 },
          },
        },
      }) as never
    );

    renderWorkDetail();
    expect(await screen.findByTestId("channels-view")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "自动推进" }));

    expect(await screen.findByText(/自动推进中 · 0 步 · 快轮询/)).toBeTruthy();
    expect(screen.getByText(/阻塞原因 当前阶段产出还未满足规则检查/)).toBeTruthy();
  });

  it("renders persistent failure detail when auto-run starts in failed state", async () => {
    vi.mocked(createAutoRunJob).mockResolvedValueOnce(
      createAutoRunJobResponse({
        status: "failed",
        error: "Request timed out",
      }) as never
    );

    renderWorkDetail();
    expect(await screen.findByTestId("channels-view")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "自动推进" }));

    expect(await screen.findByText("自动推进失败")).toBeTruthy();
    expect(screen.getByText("失败详情 Request timed out")).toBeTruthy();
  });

  it("renders persistent failure detail from error category fallback", async () => {
    vi.mocked(createAutoRunJob).mockResolvedValueOnce(
      createAutoRunJobResponse({
        status: "failed",
        error: null,
        payload: {
          max_steps: 6,
          stop_stage: "draft_available",
          timeout: 120,
          pause_requested: false,
          metrics: {
            started_at: "2026-04-03T10:00:00Z",
            ended_at: "2026-04-03T10:02:00Z",
            total_duration_ms: 120000,
            steps_total: 0,
            steps_deduped: 0,
            proxy_ms_total: 0,
            send_ms_total: 0,
            snapshot_ms_total: 0,
            last_snapshot_ms: 0,
            error_step_id: null,
            error_category: "request_timeout",
            last_blocking_reason: null,
            last_blocking_message: null,
            last_snapshot_diagnostics: {},
          },
        },
      }) as never
    );

    renderWorkDetail();
    expect(await screen.findByTestId("channels-view")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "自动推进" }));

    expect(await screen.findByText("自动推进失败")).toBeTruthy();
    expect(screen.getByText("失败详情 request_timeout")).toBeTruthy();
  });

  it("restores the previous view state with browser back and forward", async () => {
    const user = userEvent.setup();

    renderWorkDetail();

    expect(await screen.findByTestId("channels-view")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "tab-posts" }));
    expect(await screen.findByTestId("posts-view")).toBeTruthy();
    await waitFor(() => {
      expect(window.location.search).toContain("tab=posts");
      expect(window.location.search).toContain("post=post-world");
    });

    await user.click(screen.getByRole("button", { name: "select-post-rules" }));
    await waitFor(() => {
      expect(window.location.search).toContain("post=post-rules");
    });

    await user.click(screen.getByRole("button", { name: "tab-chapters" }));
    expect(await screen.findByTestId("chapters-view")).toBeTruthy();

    window.history.back();
    window.dispatchEvent(new PopStateEvent("popstate"));

    expect(await screen.findByTestId("posts-view")).toBeTruthy();
    await waitFor(() => {
      expect(window.location.search).toContain("tab=posts");
      expect(window.location.search).toContain("post=post-rules");
    });

    window.history.forward();
    window.dispatchEvent(new PopStateEvent("popstate"));

    expect(await screen.findByTestId("chapters-view")).toBeTruthy();
    await waitFor(() => {
      expect(window.location.search).toContain("tab=chapters");
    });
  });
});
